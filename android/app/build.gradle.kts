plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.znikang.aifight"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.znikang.aifight"
        minSdk = 26
        targetSdk = 35
        val runNumber = System.getenv("GITHUB_RUN_NUMBER")
        val commit = System.getenv("GITHUB_SHA")?.take(7) ?: "local"
        // Minutes since mid-2025: grows for every build, so one installs over another.
        versionCode = ((System.currentTimeMillis() / 60_000L) - 29_000_000L).toInt()
        versionName = if (runNumber != null) "build $runNumber ($commit)" else "local"
    }

    // The game itself is the web/ folder at the repo root; it ships inside the APK as assets
    // and is served to this phone's WebView and to other phones' browsers by GameServer.
    sourceSets {
        getByName("main") { assets.srcDir("../../web") }
    }

    // Fixed debug key so every CI build installs over the previous one.
    signingConfigs {
        getByName("debug") {
            storeFile = file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }

    buildTypes {
        getByName("debug") { signingConfig = signingConfigs.getByName("debug") }
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("com.google.android.gms:play-services-code-scanner:16.1.0")  // QR code 掃描（不需要相機權限）
    testImplementation("junit:junit:4.13.2")
}
