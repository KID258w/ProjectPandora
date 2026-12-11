import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

val pandoraLocalProperties = Properties().apply {
    val localPropertiesFile = rootProject.file("local.properties")
    if (localPropertiesFile.exists()) {
        localPropertiesFile.inputStream().use { stream -> load(stream) }
    }
}

fun pandoraPushProperty(name: String, environmentName: String): String =
    providers.gradleProperty(name).orNull
        ?: pandoraLocalProperties.getProperty(name)?.trim()
        ?: providers.environmentVariable(environmentName).orNull
        ?: ""

fun buildConfigString(value: String): String =
    "\"${value.replace("\\", "\\\\").replace("\"", "\\\"")}\""

val pandoraEmasAppKey = pandoraPushProperty("pandoraEmasAppKey", "PANDORA_EMAS_APP_KEY")
val pandoraEmasAppSecret = pandoraPushProperty("pandoraEmasAppSecret", "PANDORA_EMAS_APP_SECRET")
val pandoraHuaweiAppId = pandoraPushProperty("pandoraHuaweiAppId", "PANDORA_HUAWEI_APP_ID")
val pandoraOppoAppKey = pandoraPushProperty("pandoraOppoAppKey", "PANDORA_OPPO_APP_KEY")
val pandoraOppoAppSecret = pandoraPushProperty("pandoraOppoAppSecret", "PANDORA_OPPO_APP_SECRET")
val pandoraVivoAppId = pandoraPushProperty("pandoraVivoAppId", "PANDORA_VIVO_APP_ID")
val pandoraVivoAppKey = pandoraPushProperty("pandoraVivoAppKey", "PANDORA_VIVO_APP_KEY")

// Phone and emulator reach the host backend through `adb reverse tcp:8000 tcp:8000`.
// Run scripts/connect-android-backend.sh before using the app on a connected device.
val pandoraApiBaseUrl = providers.gradleProperty("pandoraApiBaseUrl")
    .orElse("http://127.0.0.1:8000/")
    .get()

android {
    namespace = "com.projectpandora.app"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "com.projectpandora.app"
        minSdk = 24
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"

        buildConfigField("String", "API_BASE_URL", "\"$pandoraApiBaseUrl\"")
        buildConfigField("String", "EMAS_APP_KEY", buildConfigString(pandoraEmasAppKey))
        buildConfigField("String", "EMAS_APP_SECRET", buildConfigString(pandoraEmasAppSecret))
        buildConfigField("String", "HUAWEI_APP_ID", buildConfigString(pandoraHuaweiAppId))
        buildConfigField("String", "OPPO_APP_KEY", buildConfigString(pandoraOppoAppKey))
        buildConfigField("String", "OPPO_APP_SECRET", buildConfigString(pandoraOppoAppSecret))
        buildConfigField("String", "VIVO_APP_ID", buildConfigString(pandoraVivoAppId))
        buildConfigField("String", "VIVO_APP_KEY", buildConfigString(pandoraVivoAppKey))

        manifestPlaceholders["huaweiAppId"] = pandoraHuaweiAppId
        manifestPlaceholders["vivoAppId"] = pandoraVivoAppId
        manifestPlaceholders["vivoAppKey"] = pandoraVivoAppKey

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    buildTypes {
        debug {
            manifestPlaceholders["usesCleartextTraffic"] = "true"
        }
        release {
            manifestPlaceholders["usesCleartextTraffic"] = "false"
            optimization {
                enable = false
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.retrofit.core)
    implementation(libs.retrofit.converter.gson)
    implementation(libs.okhttp.core)
    implementation(libs.emas.push)
    implementation(libs.emas.third.push)
    implementation(libs.emas.third.push.huawei)
    implementation(libs.emas.third.push.oppo)
    implementation(libs.emas.third.push.vivo)
    implementation(libs.markdown.renderer.android)
    implementation(libs.markdown.renderer.m3)
    testImplementation(libs.junit)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
    debugImplementation(libs.androidx.compose.ui.tooling)
}
