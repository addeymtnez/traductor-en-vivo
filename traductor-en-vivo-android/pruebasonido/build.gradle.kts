// App mínima que hace de «YouTube» en las pruebas: suena en inglés para que la otra la escuche.
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "app.pruebasonido"
    compileSdk = 35
    defaultConfig { minSdk = 29; targetSdk = 34 }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
