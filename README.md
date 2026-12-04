# 围棋数子助手 · Android 版

把本文件夹上传到 GitHub，云端会自动构建出可安装的 APK。你本机无需安装 Java / Android SDK，也无需放开防火墙。

## 一、准备 GitHub 账号

1. 打开 <https://github.com>，点右上角 **Sign up** 注册（免费）。
2. 邮箱验证后即可。

## 二、创建仓库并上传代码

1. 登录 GitHub，点右上角 **+ → New repository**。
2. Repository name 填 `go-analyzer`（任意英文名均可）。
3. 选择 **Public**（公开仓库，Actions 完全免费不限时长），点 **Create repository**。
4. 进入仓库页面，点 **Add file → Upload files**。
5. 把本文件夹内的**全部内容**（`main.py`、`go_core.py`、`buildozer.spec`、`.github` 文件夹）拖进去：
   - 注意 `.github` 是隐藏文件夹，也要一起上传（Windows 下直接拖整个文件夹内容即可）。
6. 页面上滚到底部，点 **Commit changes**。

> 🚨 **关键：绝对不要"新建文件 → 复制粘贴 YAML 内容"！** YAML 靠**空格缩进**表达结构，网页复制粘贴极容易把缩进吃掉，导致 workflow 解析失败。请务必**把文件本身作为附件上传**（拖拽文件），不要粘贴文本。

> 上传后 Actions 会自动开始构建（因为 `.github/workflows/build-apk.yml` 已配置好）。

**⚠️ 如果上传后 Actions 没有开始构建**，多半是隐藏文件夹 `.github` 没传上去（网页上传有时会漏掉隐藏目录）。用下面方法补传，**全程不粘贴文本**：

- **方法 A（网页，推荐）**：
  1. 在仓库页面点 **Add file → Create new file**，文件名栏**直接输入** `.github/workflows/build-apk.yml`（GitHub 会自动创建中间目录）。
  2. 内容先随便写一行 `# placeholder`（只是为了让文件能提交），点 **Commit changes**。
  3. 然后点 **Add file → Upload files**，把本文件夹根目录的 `build-apk.yml` **文件本身**拖进去覆盖它，提交。这样缩进 100% 保留。
- **方法 B（Git 命令）**：在本文件夹打开命令行，依次执行：
  ```
  git init
  git add .
  git commit -m "init"
  git branch -M main
  git remote add origin https://github.com/你的用户名/go-analyzer.git
  git push -u origin main
  ```
  （第 5 行的地址换成你自己仓库的地址）

## 三、下载 APK

1. 在仓库页面点顶部 **Actions** 标签。
2. 左侧点最新一次 workflow run（标题"构建围棋数子助手 APK"）。
3. 等构建完成（首次约 20-40 分钟，之后有缓存会更快）。成功后页面下方 **Artifacts** 区域会出现 `围棋数子助手-APK`。
4. 点击下载，解压得到一个 `.apk` 文件。
5. 也可手动触发：Actions 页面 → 右侧 **Run workflow** → 绿色按钮。

## 四、手机安装

1. 把 APK 传到手机（微信文件传输助手 / 数据线 / 邮件均可）。
2. 手机上点击 APK 安装。
3. 若提示"禁止安装未知来源应用"，到 **设置 → 安全 → 安装未知应用** 给所用应用（如文件管理器/浏览器）授权即可。
4. 首次打开会请求 **相机** 和 **存储** 权限，拍照识别 / 相册识别需要，点数落子等功能不需要。

## 五、App 功能

- **多路棋盘**：底部"新建棋盘"，可同时管理多盘棋（9/13/19 或自定义 5-25 路）。
- **轮到黑/白**：顶部按钮切换，影响辅助推荐为谁计算。
- **落子**：直接点击棋盘交点落子。
- **标死子**：切换到"标死子"模式，点击棋子打红叉（数子时死子计为对方的子）。
- **拍照识别 / 相册识别**：拍摄或选择棋盘照片，输入路数后自动识别局面（识别后请人工校对）。
- **导入 SGF**：从手机文件选择 `.sgf` 棋谱，或点"粘贴SGF"直接粘贴棋谱文本。
- **数子**：按中国规则（黑贴 3.75 子）判胜负。
- **推荐**：为当前行棋方给出前 5 个建议落子点（棋盘上橙色圈）。

## 六、常见问题

**Q: 构建失败怎么办？**
进入 Actions 的失败 run，点开红色的"构建 APK"步骤查看日志。构建步骤会把完整日志保存到 `build-output.log`，并在失败时**自动打印最后 100 行**到页面上。请把那段以 `Error` / `error:` / `FAILED` 开头的红色文字发出来。

**注意区分两类信息：**
- **报错日志**：红色文字、含 `Error` / `Traceback` / `exit code 1`，在步骤详情页里。
- **workflow 源码**：`- name:` / `if:` / `run:` 这些 YAML 代码，不是错误。

常见原因：
- 网页粘贴导致 YAML 缩进丢失 → 按第二节的方法用**上传文件**方式重新提交 workflow。
- `Android Gradle plugin requires Java 17 to run. You are currently using Java 11.` → runner 默认 `JAVA_HOME` 指向 Java 11，`apt` 装 17 也不会切换。本配置已加 `actions/setup-java@v4` 步骤显式设置 Java 17，并在构建开头打印 `java -version` 供核对。请确认 GitHub 上的 workflow 含该步骤。
- 依赖下载超时 → 重新 Run workflow 即可。
- `ImportError: cannot import name 'capture_logging'` 或 `charset_normalizer ... whl is not a supported wheel` → p4a master 分支 2026 年已知 bug，本配置已通过 `p4a.branch = develop` + 固定 pip 25.2 规避。
- `Node.js 20 is deprecated` 只是警告，不是失败原因，可忽略。

**Q: 按钮文字全是方框带 X（豆腐块）？**
这是 Android 上 Kivy 默认字体 Roboto 不含中文字符导致的。本配置已修复：`main.py` 会把 `NotoSansSC-Regular.otf`（思源黑体简体子集）注册为默认字体，workflow 在构建时自动下载该字体并打包进 APK。**无需你手动上传字体文件**。若重新构建后仍是豆腐块，确认 GitHub 上的 `main.py`、`buildozer.spec`、workflow 三处都已更新到最新版。

**Q: 点"拍照识别/相册识别"提示"当前环境不支持"？**
原因是早期版本 `buildozer.spec` 的 `requirements` 漏了 `plyer`，APK 里没有相机/文件选择库。本版本已修复：
- `requirements` 加入 `plyer` 和 `pyjnius`（plyer 的 Android 后端）；
- 权限声明加入 `READ_MEDIA_IMAGES`（Android 13+ 必需）；
- `main.py` 启动时用 `android.permissions` 运行时申请相机/存储权限（Android 6+ 必需，仅在 Manifest 声明不够）。

若更新后仍提示，注意新版本的提示会显示具体错误原因（如"相机模块未加载：xxx"），请把这行文字发来即可定位。**首次使用请在系统弹窗中允许相机和存储/照片权限，否则拍照和相册无法工作。**

**Q: 授权时提示"权限与系统版本不一致"（Android 15 / API 35）？**
原因是旧版本同时声明了已废弃的 `READ_EXTERNAL_STORAGE`/`WRITE_EXTERNAL_STORAGE` 和新的 `READ_MEDIA_IMAGES`，Android 15 会认为权限声明与 targetSdk 不匹配而给出兼容性提示。本版本已修复：`buildozer.spec` 的权限精简为只保留 `CAMERA`，`main.py` 运行时也只申请相机权限。

原理：相册选图走的是 plyer 的 SAF 系统文件选择器（`ACTION_GET_CONTENT`），你选中的图片会自动获得临时 URI 授权，**不需要任何存储权限**。所以去掉存储权限后，相册功能依然可用，同时消除了版本不一致提示。

**Q: 导入 SGF 或选相册图片后，棋盘没有出现棋子？**
这是同一个根因：Android 文件选择器返回的是 `content://` URI（不是真实文件路径），早期版本直接用 `open()`/`Image.open()` 打开，导致读取失败。本版本已修复：`main.py` 的 `_resolve_file_path()` 用 `ContentResolver.openInputStream()` 把 URI 读成临时文件，SGF 导入和相册识别都已接入。选图/选 SGF 后会：
- 提示"识别失败：xxx" → 请把具体错误发来；
- 提示"已识别 N 路网格，但未识别到棋子" → 照片光线/角度或路数选择问题，请正对棋盘重拍；
- 提示"识别完成（N路，M枚棋子）" → 成功，识别后可手动校对。
- SGF 导入成功会提示"已导入 SGF（N路）"；若提示"SGF 读取失败：xxx"，请把错误文字发来。

**Q: 改了配置后怎么重新构建？**
把更新后的 `buildozer.spec` / `.github/workflows/build-apk.yml` 重新上传到 GitHub 并提交，Actions 会自动重新构建；或在 Actions 页面点 **Run workflow** 手动触发。首次构建约 20-40 分钟。

**Q: 私有仓库可以吗？**
可以，但私有仓库每月只有 2000 分钟免费额度（Linux 1:1 计时）。公开仓库完全免费不限时长，推荐公开。

**Q: 识别不准？**
拍照识别受光线、角度影响。建议：正对棋盘、光线均匀、只拍棋盘区域。识别后用"落子"模式点错的子可重新设置（先清空再摆），或用"标死子"修正。

**Q: 需要 Google Play 上架吗？**
不需要，APK 直接安装即可使用。

## 七、文件说明

| 文件 | 作用 |
|------|------|
| `main.py` | Kivy 界面（棋盘绘制、交互、相机/文件调用） |
| `go_core.py` | 核心逻辑（规则、数子、SGF、AI、纯 PIL 图像识别） |
| `buildozer.spec` | 打包配置（依赖、权限、SDK 版本） |
| `.github/workflows/build-apk.yml` | GitHub Actions 自动构建脚本 |
| `build-apk.yml` | 上面 workflow 的副本，供网页手动补传时用 |
