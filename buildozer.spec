[app]
title = Mahsoob
package.name = mahsoob
package.domain = org.mahsoob.app
source.dir = .
source.include_exts = py,kv,png,jpg,atlas,svg,json,txt
version = 0.2.0
requirements = python3,kivy
orientation = portrait
fullscreen = 0
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.api = 33
android.minapi = 23
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
android.build_tools_version = 35.0.0
