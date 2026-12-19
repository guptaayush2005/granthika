package com.egranthakya.app

import android.annotation.SuppressLint
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.delay

private const val HOME_URL = "https://granthika-tawny.vercel.app"

private val NavyDeep = Color(0xFF06101F)
private val NavyMid = Color(0xFF0A192F)
private val RoyalBlue = Color(0xFF1D4ED8)
private val GoldAccent = Color(0xFFC9A227)

class MainActivity : ComponentActivity() {

    private var webViewRef: WebView? = null
    private var pendingOAuthUrl: String? = null
    private var filePathCallback: ValueCallback<Array<Uri>>? = null
    private var isConnectedState = mutableStateOf(true)
    private var connectivityCallback: ConnectivityManager.NetworkCallback? = null
    private lateinit var secureSessionStore: SecureSessionStore

    private inner class GranthakyaAuthBridge {
        @JavascriptInterface
        fun saveSession(accessToken: String, refreshToken: String, userJson: String) {
            secureSessionStore.saveSession(accessToken, refreshToken, userJson)
            runOnUiThread { CookieManager.getInstance().flush() }
        }

        @JavascriptInterface
        fun getAccessToken(): String = secureSessionStore.getAccessToken()

        @JavascriptInterface
        fun getRefreshToken(): String = secureSessionStore.getRefreshToken()

        @JavascriptInterface
        fun getUserJson(): String = secureSessionStore.getUserJson()

        @JavascriptInterface
        fun clearSession() {
            secureSessionStore.clear()
            runOnUiThread {
                CookieManager.getInstance().removeAllCookies(null)
                CookieManager.getInstance().flush()
            }
        }

        @JavascriptInterface
        fun onSessionTerminated(message: String) {
            secureSessionStore.clear()
            val notice = message.ifBlank {
                "Your session has been terminated by the administrator. Please login again."
            }
            runOnUiThread {
                CookieManager.getInstance().removeAllCookies(null)
                CookieManager.getInstance().flush()
                Toast.makeText(this@MainActivity, notice, Toast.LENGTH_LONG).show()
                webViewRef?.loadUrl("$HOME_URL/login.html?reason=terminated")
            }
        }
    }

    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val callback = filePathCallback ?: return@registerForActivityResult
        val uris = WebChromeClient.FileChooserParams.parseResult(result.resultCode, result.data)
        callback.onReceiveValue(uris)
        filePathCallback = null
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        secureSessionStore = SecureSessionStore(applicationContext)
        pendingOAuthUrl = extractOAuthCallbackUrl(intent)
        enableEdgeToEdge()
        isConnectedState.value = hasActiveInternet()
        registerConnectivityObserver()

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                val wv = webViewRef
                if (wv != null && wv.canGoBack()) {
                    wv.goBack()
                } else {
                    finish()
                }
            }
        })

        setContent {
            Surface(
                modifier = Modifier
                    .fillMaxSize()
                    .background(NavyDeep)
                    .systemBarsPadding(),
                color = NavyDeep
            ) {
                EGranthakyaAppScreen(
                    isOnline = isConnectedState.value,
                    onCheckConnectivity = {
                        val online = hasActiveInternet()
                        isConnectedState.value = online
                        online
                    },
                    onWebViewReady = { wv ->
                        wv.addJavascriptInterface(GranthakyaAuthBridge(), "GranthakyaAuth")
                        webViewRef = wv
                        val targetUrl = pendingOAuthUrl
                        if (targetUrl != null) {
                            pendingOAuthUrl = null
                            wv.loadUrl(targetUrl)
                            true
                        } else {
                            false
                        }
                    },
                    onOpenExternal = ::openExternalUrl,
                    onFileChooser = { callback, intent ->
                        filePathCallback?.onReceiveValue(null)
                        filePathCallback = callback
                        try {
                            fileChooserLauncher.launch(intent)
                            true
                        } catch (_: Exception) {
                            filePathCallback = null
                            false
                        }
                    },
                    onDownloadFile = ::enqueueDownload
                )
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val callbackUrl = extractOAuthCallbackUrl(intent) ?: return
        val wv = webViewRef
        if (wv != null) {
            wv.loadUrl(callbackUrl)
        } else {
            pendingOAuthUrl = callbackUrl
        }
    }

    private fun extractOAuthCallbackUrl(intent: Intent?): String? {
        val uri = intent?.data ?: return null
        if (uri.scheme?.lowercase() != "egranthakya" || uri.host?.lowercase() != "auth") {
            return null
        }
        val oauthCode = uri.getQueryParameter("oauth_code")
        val oauthError = uri.getQueryParameter("oauth_error")
        return when {
            !oauthCode.isNullOrBlank() ->
                "$HOME_URL/login.html?oauth_code=${Uri.encode(oauthCode)}"
            !oauthError.isNullOrBlank() ->
                "$HOME_URL/login.html?oauth_error=${Uri.encode(oauthError)}"
            else -> null
        }
    }

    override fun onResume() {
        super.onResume()
        // Immediately re-validate active session when returning to app / after unlock
        webViewRef?.evaluateJavascript(
            "window.dispatchEvent(new Event('granthakya:resume'));",
            null
        )
    }

    override fun onPause() {
        super.onPause()
        CookieManager.getInstance().flush()
    }

    override fun onStop() {
        super.onStop()
        CookieManager.getInstance().flush()
    }

    override fun onDestroy() {
        super.onDestroy()
        connectivityCallback?.let { cb ->
            runCatching {
                val cm = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
                cm.unregisterNetworkCallback(cb)
            }
        }
        webViewRef?.destroy()
        webViewRef = null
    }

    private fun hasActiveInternet(): Boolean {
        val cm = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(network) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    }

    private fun registerConnectivityObserver() {
        val cm = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                runOnUiThread { isConnectedState.value = true }
            }

            override fun onLost(network: Network) {
                runOnUiThread { isConnectedState.value = hasActiveInternet() }
            }
        }
        connectivityCallback = callback
        runCatching {
            val req = NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .build()
            cm.registerNetworkCallback(req, callback)
        }
    }

    private fun openExternalUrl(url: String) {
        runCatching {
            val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
            startActivity(intent)
        }.onFailure {
            Toast.makeText(this, "No app found to open link", Toast.LENGTH_SHORT).show()
        }
    }

    private fun enqueueDownload(url: String, userAgent: String, contentDisposition: String, mimeType: String) {
        if (url.startsWith("blob:") || url.startsWith("data:")) {
            openExternalUrl(url)
            return
        }
        runCatching {
            val request = DownloadManager.Request(Uri.parse(url)).apply {
                setMimeType(mimeType)
                addRequestHeader("User-Agent", userAgent)
                val cookies = CookieManager.getInstance().getCookie(url)
                if (!cookies.isNullOrBlank()) {
                    addRequestHeader("Cookie", cookies)
                }
                val fileName = URLUtil.guessFileName(url, contentDisposition, mimeType)
                setTitle(fileName)
                setDescription("Downloading from e-Granthakya")
                setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName)
            }
            val dm = getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
            dm.enqueue(request)
            Toast.makeText(this, "Downloading file to Downloads...", Toast.LENGTH_SHORT).show()
        }.onFailure {
            openExternalUrl(url)
        }
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun EGranthakyaAppScreen(
    isOnline: Boolean,
    onCheckConnectivity: () -> Boolean,
    onWebViewReady: (WebView) -> Boolean,
    onOpenExternal: (String) -> Unit,
    onFileChooser: (ValueCallback<Array<Uri>>, Intent) -> Boolean,
    onDownloadFile: (String, String, String, String) -> Unit,
) {
    var progress by remember { mutableIntStateOf(0) }
    var isLoading by remember { mutableStateOf(true) }
    var hasPageLoadedOnce by remember { mutableStateOf(false) }
    var minSplashElapsed by remember { mutableStateOf(false) }
    var loadErrorMessage by remember { mutableStateOf<String?>(null) }
    var webViewInstance by remember { mutableStateOf<WebView?>(null) }

    LaunchedEffect(Unit) {
        delay(1000L)
        minSplashElapsed = true
    }

    // Timeout fallback so splash never blocks forever on slow Render cold-starts
    LaunchedEffect(Unit) {
        delay(9000L)
        hasPageLoadedOnce = true
    }

    val showSplash = !minSplashElapsed || (!hasPageLoadedOnce && loadErrorMessage == null && isOnline)

    Box(modifier = Modifier.fillMaxSize().background(NavyDeep)) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { ctx ->
                WebView(ctx).apply {
                    CookieManager.getInstance().setAcceptCookie(true)
                    CookieManager.getInstance().setAcceptThirdPartyCookies(this, true)

                    settings.apply {
                        javaScriptEnabled = true
                        domStorageEnabled = true
                        databaseEnabled = true
                        loadWithOverviewMode = true
                        useWideViewPort = true
                        setSupportZoom(true)
                        builtInZoomControls = true
                        displayZoomControls = false
                        allowFileAccess = false
                        mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                        // Strip "; wv" marker so Google OAuth 2.0 allows sign-in inside the WebView session
                        userAgentString = userAgentString.replace("; wv", "")
                    }

                    setDownloadListener { url, ua, cd, mime, _ ->
                        onDownloadFile(url, ua, cd, mime)
                    }

                    webChromeClient = object : WebChromeClient() {
                        override fun onProgressChanged(view: WebView?, newProgress: Int) {
                            progress = newProgress
                            isLoading = newProgress < 100
                        }

                        override fun onShowFileChooser(
                            webView: WebView?,
                            filePathCallback: ValueCallback<Array<Uri>>?,
                            fileChooserParams: FileChooserParams?
                        ): Boolean {
                            val callback = filePathCallback ?: return false
                            val intent = fileChooserParams?.createIntent() ?: return false
                            return onFileChooser(callback, intent)
                        }
                    }

                    webViewClient = object : WebViewClient() {
                        override fun onPageStarted(view: WebView?, url: String?, favicon: Bitmap?) {
                            super.onPageStarted(view, url, favicon)
                            isLoading = true
                            loadErrorMessage = null
                        }

                        override fun onPageFinished(view: WebView?, url: String?) {
                            super.onPageFinished(view, url)
                            isLoading = false
                            hasPageLoadedOnce = true
                            CookieManager.getInstance().flush()
                        }

                        override fun onReceivedError(
                            view: WebView?,
                            request: WebResourceRequest?,
                            error: WebResourceError?
                        ) {
                            super.onReceivedError(view, request, error)
                            if (request?.isForMainFrame == true) {
                                isLoading = false
                                loadErrorMessage = error?.description?.toString()
                                    ?: "Unable to reach e-Granthakya server."
                            }
                        }

                        override fun shouldOverrideUrlLoading(
                            view: WebView?,
                            request: WebResourceRequest?
                        ): Boolean {
                            val url = request?.url?.toString() ?: return false
                            val scheme = request.url.scheme?.lowercase() ?: ""
                            if (scheme in setOf("mailto", "tel", "whatsapp", "intent")) {
                                onOpenExternal(url)
                                return true
                            }
                            val host = request.url.host?.lowercase() ?: ""
                            val path = request.url.path?.lowercase() ?: ""
                            // Open Google OAuth in the real system browser (Chrome) so device Google accounts
                            // appear cleanly without WebView OAuth restrictions, then deep-link back via egranthakya://auth
                            val isAppHost = host.endsWith("granthika-tawny.vercel.app") ||
                                host.endsWith("granthika.onrender.com")
                            if (isAppHost && path == "/api/auth/google/login") {
                                val extUri = request.url.buildUpon()
                                    .apply {
                                        if (request.url.getQueryParameter("client") == null) {
                                            appendQueryParameter("client", "android")
                                        }
                                    }
                                    .build()
                                onOpenExternal(extUri.toString())
                                return true
                            }
                            if (host.endsWith("accounts.google.com")) {
                                onOpenExternal(url)
                                return true
                            }
                            val stayInApp = isAppHost ||
                                host.endsWith("accounts.youtube.com") ||
                                host.endsWith("googleusercontent.com")
                            if (!stayInApp && (scheme == "http" || scheme == "https")) {
                                onOpenExternal(url)
                                return true
                            }
                            return false
                        }
                    }

                    val loadedDeepLink = onWebViewReady(this)
                    if (!loadedDeepLink) {
                        loadUrl(HOME_URL)
                    }
                    webViewInstance = this
                }
            }
        )

        if (isLoading && !showSplash && loadErrorMessage == null) {
            LinearProgressIndicator(
                progress = { (progress / 100f).coerceIn(0.05f, 1f) },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(3.dp)
                    .align(Alignment.TopCenter),
                color = GoldAccent,
                trackColor = NavyDeep.copy(alpha = 0.4f)
            )
        }

        if (!isOnline || loadErrorMessage != null) {
            OfflineRetryOverlay(
                isOnline = isOnline,
                errorDetail = loadErrorMessage,
                onRetry = {
                    if (onCheckConnectivity()) {
                        loadErrorMessage = null
                        isLoading = true
                        webViewInstance?.reload()
                    }
                },
                onLoadHome = {
                    if (onCheckConnectivity()) {
                        loadErrorMessage = null
                        isLoading = true
                        webViewInstance?.loadUrl(HOME_URL)
                    }
                }
            )
        }

        AnimatedVisibility(
            visible = showSplash,
            exit = fadeOut()
        ) {
            SplashScreenOverlay()
        }
    }
}

@Composable
private fun SplashScreenOverlay() {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    colors = listOf(NavyDeep, NavyMid, Color(0xFF112240))
                )
            ),
        contentAlignment = Alignment.Center
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.padding(32.dp)
        ) {
            Image(
                painter = painterResource(id = R.drawable.granthika_splash_logo),
                contentDescription = "e-Granthakya Logo",
                modifier = Modifier
                    .size(148.dp)
                    .clip(CircleShape)
                    .border(2.5.dp, GoldAccent, CircleShape)
            )
            Spacer(modifier = Modifier.height(20.dp))
            Text(
                text = "e-Granthakya",
                color = GoldAccent,
                fontSize = 28.sp,
                fontWeight = FontWeight.ExtraBold,
                letterSpacing = 1.2.sp
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = "The Intelligent Library Management Ecosystem",
                color = Color(0xFFCBD5E1),
                fontSize = 13.sp,
                textAlign = TextAlign.Center
            )
            Spacer(modifier = Modifier.height(28.dp))
            LinearProgressIndicator(
                modifier = Modifier
                    .fillMaxWidth(0.55f)
                    .height(4.dp)
                    .clip(RoundedCornerShape(999.dp)),
                color = GoldAccent,
                trackColor = Color.White.copy(alpha = 0.15f)
            )
            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = "Connecting to Library Portal...",
                color = Color(0xFF94A3B8),
                fontSize = 12.sp
            )
        }
    }
}

@Composable
private fun OfflineRetryOverlay(
    isOnline: Boolean,
    errorDetail: String?,
    onRetry: () -> Unit,
    onLoadHome: () -> Unit
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(NavyDeep),
        contentAlignment = Alignment.Center
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
            modifier = Modifier.padding(28.dp)
        ) {
            Image(
                painter = painterResource(id = R.drawable.granthika_splash_logo),
                contentDescription = "e-Granthakya",
                modifier = Modifier
                    .size(96.dp)
                    .clip(CircleShape)
                    .border(2.dp, GoldAccent, CircleShape)
            )
            Spacer(modifier = Modifier.height(18.dp))
            Text(
                text = if (!isOnline) "No Internet Connection" else "Unable to Load Portal",
                color = Color.White,
                fontSize = 20.sp,
                fontWeight = FontWeight.Bold,
                textAlign = TextAlign.Center
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = if (!isOnline) {
                    "Please turn on mobile data or Wi-Fi and try again."
                } else {
                    errorDetail ?: "The server may be waking up. Tap Retry to reconnect."
                },
                color = Color(0xFFCBD5E1),
                fontSize = 14.sp,
                textAlign = TextAlign.Center
            )
            Spacer(modifier = Modifier.height(22.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button(
                    onClick = onRetry,
                    colors = ButtonDefaults.buttonColors(containerColor = RoyalBlue)
                ) {
                    Text("Retry", color = Color.White, fontWeight = FontWeight.SemiBold)
                }
                OutlinedButton(
                    onClick = onLoadHome,
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = GoldAccent)
                ) {
                    Text("Open Home")
                }
            }
        }
    }
}
