# e-Granthakya Android Application

- **App Name**: e-Granthakya
- **Package Name**: `com.egranthakya.app`
- **Target Website**: `https://granthika-tawny.vercel.app`
- **Version**: `1.0.0` (`versionCode = 1`)
- **Min SDK**: Android 7.0 (API 24) | **Target / Compile SDK**: Android 15 (API 35)

## Features
- Full-screen WebView wrapper preserving all GRANTHIKA website & personal library features (Registration, Email OTP, Google OAuth 2.0, OPAC search, Books browsing & reading, Dashboard, Saved Books, Reading History, PDF/receipt downloads, File uploads).
- Custom Navy & Gold GRANTHIKA splash screen (`granthika_splash_logo.png`) and multi-density launcher icons.
- Real-time internet connectivity detection (`ConnectivityManager.NetworkCallback`) + offline/error retry overlay.
- Native Android Back button navigation through WebView browsing history.
- External app routing (`mailto:`, `tel:`, `wa.me` WhatsApp alerts, and third-party e-book links).

## Signing Configuration (Secrets Kept Outside Git)
Signing keys and passwords are **never** committed to Git (`keystore.properties`, `*.jks`, and `*.keystore` are gitignored).

1. Copy `android-app/keystore.properties.example` to `android-app/keystore.properties`:
   ```properties
   storeFile=C:/Users/<you>/.granthika/e-granthakya-release.jks
   storePassword=<your-store-password>
   keyAlias=egranthakya
   keyPassword=<your-key-password>
   ```
   *(Or set environment variables `ANDROID_KEYSTORE_PATH`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`.)*

## Build Signed Release APK
```powershell
cd android-app
.\gradlew.bat assembleRelease
```
The signed APK is generated at:
`android-app/app/build/outputs/apk/release/app-release.apk`

## Install & Verify via ADB / Android Device Hub
```powershell
adb install -r android-app/app/build/outputs/apk/release/app-release.apk
adb shell am start -n com.egranthakya.app/.MainActivity
```
