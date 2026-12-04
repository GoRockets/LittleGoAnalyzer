[app]

# 应用信息
title = 围棋数子助手
package.name = goanalyzer
package.domain = org.linxj.go

# 源码
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,sgf,otf,ttf
source.exclude_exts = spec,md,yml,yaml,pyc
# 中文字体（构建时由 workflow 下载；本地若无此文件也不影响构建）
source.include_patterns = *.otf
source.exclude_dirs = .github,bin,build,.buildozer,__pycache__

# 版本
version = 1.0.0

# 依赖：Kivy + Pillow + plyer（相机/文件选择）+ pyjnius（plyer 的 Android 后端）
# plyer 必须显式列出，否则 APK 里不含它，拍照/相册功能会报"当前环境不支持"
requirements = python3,kivy,pillow,plyer,pyjnius

# 屏幕方向：竖屏
orientation = portrait

# Android 权限：只需 CAMERA（拍照用）。
# 相册选图走 plyer 的 SAF 系统文件选择器（ACTION_OPEN_DOCUMENT），用户选中的
# 文件会自动获得临时 URI 授权，无需任何存储权限。
# 不声明 READ/WRITE_EXTERNAL_STORAGE、READ_MEDIA_IMAGES：这些在 Android 13+ 已废弃，
# Android 15 上同时声明新旧权限会触发"权限与系统版本不一致"的兼容性提示。
android.permissions = CAMERA
android.api = 35
android.minapi = 21
android.accept_sdk_license = True

# 关键：2026 年 8 月起 p4a 的 master 分支默认构建已损坏
# （ImportError: cannot import name 'capture_logging'），修复只在 develop 分支。
# 必须用 develop，否则云端构建会失败。
p4a.branch = develop

# 其他平台留空
osx.python_version = 3
osx.kivy_version = 2.3.1
ios.kivy_ios_url = https://github.com/kivy/kivy-ios
ios.kivy_ios_branch = master
ios.ios_deploy_url = https://github.com/phonegap/ios-deploy
ios.ios_deploy_branch = 1.10.0

# 日志
log_level = 2

[buildozer]
log_level = 2
warn_on_root = 1
