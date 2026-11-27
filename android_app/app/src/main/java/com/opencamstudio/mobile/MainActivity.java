package com.opencamstudio.mobile;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.http.SslError;
import android.os.Bundle;
import android.view.WindowManager;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.LinearLayout;

public class MainActivity extends Activity {
    private static final int PERM_REQ = 1001;
    private static final String PREFS = "opencam_prefs";
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        webView = new WebView(this);
        setContentView(webView);

        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                // Auto-accept local OpenCam Studio self-signed certificate
                handler.proceed();
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> request.grant(request.getResources()));
            }
        });

        requestNeededPermissions();
    }

    private void requestNeededPermissions() {
        String[] perms = { Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO };
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED ||
            checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(perms, PERM_REQ);
        } else {
            connectOrPromptIp();
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        connectOrPromptIp();
    }

    private void connectOrPromptIp() {
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        String savedUrl = prefs.getString("server_url", "https://192.168.1.100:8080");

        EditText input = new EditText(this);
        input.setText(savedUrl);
        LinearLayout box = new LinearLayout(this);
        box.setPadding(40, 20, 40, 10);
        box.addView(input);

        new AlertDialog.Builder(this)
            .setTitle("Connect to OpenCam Studio PC")
            .setMessage("Enter your PC address (Wi-Fi https://IP:8080 or USB http://localhost:8088):")
            .setView(box)
            .setCancelable(false)
            .setPositiveButton("Connect", (d, w) -> {
                String url = input.getText().toString().trim();
                prefs.edit().putString("server_url", url).apply();
                webView.loadUrl(url);
            })
            .show();
    }
}
