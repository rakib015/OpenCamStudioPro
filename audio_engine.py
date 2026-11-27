import sounddevice as sd
import numpy as np
import threading
import queue
import time
import wave
import os

class AudioEngine:
    def __init__(self, sample_rate=44100, channels=1):
        self.sample_rate = sample_rate
        self.channels = channels
        self.audio_queue = queue.Queue(maxsize=150)
        self.stream = None
        self.is_running = False
        self.current_device = None
        
        # Audio controls
        self.volume = 1.0 # 0.0 to 2.0
        self.muted = False
        self.noise_gate_enabled = True
        self.noise_gate_threshold = 0.015 # RMS cutoff for silence
        self.high_pass_enabled = True
        self.limiter_enabled = True
        
        # Metering
        self.vu_level = 0.0 # 0.0 to 1.0
        self.peak_level = 0.0
        self.peak_decay_time = time.time()
        self.db_level = -60.0 # dBFS

        # Audio recording state
        self.is_recording = False
        self.wav_writer = None
        self.wav_lock = threading.Lock()
        self.record_filename = None

    @staticmethod
    def get_output_devices():
        devices = []
        try:
            dev_list = sd.query_devices()
            for idx, dev in enumerate(dev_list):
                if dev['max_output_channels'] > 0:
                    name = dev['name']
                    devices.append({"id": idx, "name": f"{name} (#{idx})"})
        except Exception as e:
            print(f"Error querying audio devices: {e}")
        return devices

    @staticmethod
    def detect_virtual_mic_device():
        """Detects VB-Cable or VoiceMeeter virtual input devices for routing phone mic to Zoom/Discord."""
        try:
            dev_list = sd.query_devices()
            for idx, dev in enumerate(dev_list):
                if dev['max_output_channels'] > 0:
                    name_low = dev['name'].lower()
                    if "cable input" in name_low or "vb-audio" in name_low or "voicemeeter" in name_low:
                        return True, idx, dev['name']
        except Exception:
            pass
        return False, None, "No Virtual Audio Cable detected"

    def start(self, device_id=None):
        self.stop()
        self.current_device = device_id
        try:
            self.stream = sd.OutputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype='float32',
                device=device_id,
                callback=self._audio_callback,
                blocksize=1024
            )
            self.stream.start()
            self.is_running = True
            return True, "Audio playback active"
        except Exception as e:
            self.is_running = False
            return False, str(e)

    def stop(self):
        self.stop_recording()
        self.is_running = False
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
            
        while not self.audio_queue.empty():
            try:
                self.audio_queue.get_nowait()
            except Exception:
                break
        self.vu_level = 0.0
        self.peak_level = 0.0
        self.db_level = -60.0

    def start_recording(self, wav_path):
        with self.wav_lock:
            if self.is_recording:
                return False, "Already recording audio"
            try:
                self.wav_writer = wave.open(wav_path, 'wb')
                self.wav_writer.setnchannels(self.channels)
                self.wav_writer.setsampwidth(2)
                self.wav_writer.setframerate(self.sample_rate)
                self.is_recording = True
                self.record_filename = wav_path
                return True, wav_path
            except Exception as e:
                self.is_recording = False
                return False, str(e)

    def stop_recording(self):
        with self.wav_lock:
            if not self.is_recording:
                return None
            self.is_recording = False
            saved_name = self.record_filename
            if self.wav_writer:
                try:
                    self.wav_writer.close()
                except Exception:
                    pass
                self.wav_writer = None
            self.record_filename = None
            return saved_name

    def push_audio_chunk(self, raw_bytes):
        """Accepts 16-bit PCM audio buffer from phone."""
        if not self.is_running or self.muted:
            self.vu_level = 0.0
            return
            
        try:
            samples = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            if len(samples) == 0:
                return

            # 1. High Pass Filter (removes rumble below ~80Hz using simple DC block)
            if self.high_pass_enabled and len(samples) > 1:
                # First-order IIR difference
                samples[1:] = samples[1:] - 0.95 * samples[:-1]

            # 2. Volume Gain
            samples = samples * self.volume

            # 2.5 Broadcast Soft-Knee Limiter (Prevents harsh clipping & speaker crackle)
            if self.limiter_enabled:
                threshold = 0.82
                peak = float(np.max(np.abs(samples)))
                if peak > threshold:
                    excess = peak - threshold
                    scale = (threshold + np.tanh(excess * 2.5) * 0.16) / peak
                    samples = samples * scale

            # 3. RMS & Decibel Metering
            rms = float(np.sqrt(np.mean(np.square(samples))))
            if rms > 1e-5:
                db = 20.0 * np.log10(rms)
                self.db_level = max(-60.0, min(0.0, db))
            else:
                self.db_level = -60.0

            # 4. Adaptive Noise Gate (cuts background fan/room hum when not speaking)
            if self.noise_gate_enabled:
                if rms < self.noise_gate_threshold:
                    samples.fill(0)
                    rms = 0.0
                    self.db_level = -60.0

            # 5. VU Meter Smoothing & Peak Hold
            instant_vu = min(1.0, rms * 2.8)
            self.vu_level = max(instant_vu, self.vu_level * 0.88)
            
            now = time.time()
            if self.vu_level > self.peak_level:
                self.peak_level = self.vu_level
                self.peak_decay_time = now
            elif now - self.peak_decay_time > 0.8:
                self.peak_level = max(0.0, self.peak_level - 0.03)

            # 6. Push to playback queue
            chunk_size = 1024
            for i in range(0, len(samples), chunk_size):
                sub = samples[i:i+chunk_size]
                if not self.audio_queue.full():
                    self.audio_queue.put(sub)

            # 7. Write to active WAV recording
            if self.is_recording and self.wav_writer:
                try:
                    int16_samples = np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
                    with self.wav_lock:
                        if self.wav_writer:
                            self.wav_writer.writeframes(int16_samples.tobytes())
                except Exception:
                    pass
        except Exception:
            pass

    def _audio_callback(self, outdata, frames, time_info, status):
        try:
            data = self.audio_queue.get_nowait()
            if len(data) < frames:
                outdata[:len(data), 0] = data
                outdata[len(data):, 0] = 0
            else:
                outdata[:, 0] = data[:frames]
        except queue.Empty:
            outdata.fill(0)
