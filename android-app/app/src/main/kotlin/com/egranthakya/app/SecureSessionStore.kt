package com.egranthakya.app

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Hardware-backed Android Keystore AES-256-GCM persistent session storage.
 * Survives app close and device reboot without storing plaintext tokens on disk.
 */
class SecureSessionStore(context: Context) {

    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    private fun getOrCreateKey(): SecretKey {
        val keyStore = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
        val existing = keyStore.getEntry(KEY_ALIAS, null) as? KeyStore.SecretKeyEntry
        if (existing != null) return existing.secretKey

        val keyGen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER)
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .build()
        keyGen.init(spec)
        return keyGen.generateKey()
    }

    private fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val iv = cipher.iv
        val ciphertext = cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
        val ivB64 = Base64.encodeToString(iv, Base64.NO_WRAP)
        val ctB64 = Base64.encodeToString(ciphertext, Base64.NO_WRAP)
        return "$ivB64:$ctB64"
    }

    private fun decrypt(encoded: String?): String {
        if (encoded.isNullOrBlank() || !encoded.contains(":")) return ""
        return runCatching {
            val (ivB64, ctB64) = encoded.split(":", limit = 2)
            val iv = Base64.decode(ivB64, Base64.NO_WRAP)
            val ct = Base64.decode(ctB64, Base64.NO_WRAP)
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(128, iv))
            String(cipher.doFinal(ct), Charsets.UTF_8)
        }.getOrDefault("")
    }

    fun saveSession(accessToken: String, refreshToken: String, userJson: String) {
        runCatching {
            val editor = prefs.edit()
            if (accessToken.isNotBlank()) {
                editor.putString(KEY_ACCESS, encrypt(accessToken))
            }
            if (refreshToken.isNotBlank()) {
                editor.putString(KEY_REFRESH, encrypt(refreshToken))
            }
            if (userJson.isNotBlank()) {
                editor.putString(KEY_USER, encrypt(userJson))
            }
            editor.commit()
        }
    }

    fun getAccessToken(): String = decrypt(prefs.getString(KEY_ACCESS, null))

    fun getRefreshToken(): String = decrypt(prefs.getString(KEY_REFRESH, null))

    fun getUserJson(): String = decrypt(prefs.getString(KEY_USER, null))

    fun clear() {
        prefs.edit().clear().commit()
    }

    companion object {
        private const val KEYSTORE_PROVIDER = "AndroidKeyStore"
        private const val KEY_ALIAS = "egranthakya_session_aes_key"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val PREFS_NAME = "egranthakya_secure_auth"
        private const val KEY_ACCESS = "enc_access_token"
        private const val KEY_REFRESH = "enc_refresh_token"
        private const val KEY_USER = "enc_user_json"
    }
}
