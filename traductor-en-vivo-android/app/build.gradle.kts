import java.net.URI
import java.security.MessageDigest

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Reconocimiento de voz sherpa-onnx (Apache 2.0). No está en Maven, así que se descarga y se comprueba.
val sherpa = file("libs/sherpa-onnx-2.0.4.aar")
if (!sherpa.exists()) {
    sherpa.parentFile.mkdirs()
    val bytes = URI("https://huggingface.co/csukuangfj2/sherpa-onnx-libs/resolve/main/android/aar/${sherpa.name}").toURL().readBytes()
    val sum = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    check(sum == "5f52167e965994ce6f2ee5e1c5c252e116b6d77b8d5295c0b7033507c5d11211") { "sherpa-onnx cambió: $sum" }
    sherpa.writeBytes(bytes)
}

android {
    namespace = "app.traductorenvivo"
    compileSdk = 35
    defaultConfig {
        applicationId = "app.traductorenvivo"
        minSdk = 29 // desde Android 10 se puede escuchar lo que suena en otras apps
        targetSdk = 34
        versionCode = (System.currentTimeMillis() / 600_000 - 2_990_000).toInt() // siempre crece, para poder actualizar
        versionName = "1.0.$versionCode"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    signingConfigs {
        // La clave de las versiones oficiales no se publica. Sin ella, Gradle firma con la clave de pruebas de tu PC.
        if (file("debug.keystore").exists()) getByName("debug") {
            storeFile = file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }
    buildTypes {
        debug { ndk { abiFilters += listOf("x86_64") } } // para el teléfono simulado
        release {
            ndk { abiFilters += listOf("arm64-v8a") }
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    packaging.jniLibs {
        useLegacyPackaging = true // comprimidas: la descarga pesa menos
        pickFirsts += "**/libonnxruntime.so" // sherpa-onnx trae la misma versión
        excludes += setOf("**/libsherpa-onnx-c-api.so", "**/libsherpa-onnx-cxx-api.so")
    }
    lint { disable += setOf("ExpiredTargetSdkVersion", "OldTargetApi") }
}

dependencies {
    implementation(files(sherpa))
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
    val camera = "1.4.2"
    implementation("androidx.camera:camera-camera2:$camera")
    implementation("androidx.camera:camera-lifecycle:$camera")
    implementation("androidx.camera:camera-view:$camera")
    implementation("com.google.mlkit:text-recognition:16.0.1") // lee texto sin internet; el modelo va dentro
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test:rules:1.6.1")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
}
