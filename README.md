# Blender 游戏资产工作流

从玩家能做的动作出发，把需求整理成制作单，在 Blender 里制作与回读资产，再用可复跑的检查定位交互和穿模问题。适用于交互道具、可动画角色和模块化场景。

**[飞书完整文档｜AI 辅助 3D 建模与渲染工作流](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc)**　含视频拆解、工具选型、流程白板和实测图。访问权限沿用飞书设置。

**v1.1.0 · 扫描资产与 PBR 混合制作**　保留可交互结构，用实尺贴图处理大面，用外部网格补近景轮廓。新增离线选材、来源与散列检查、实例摆放、指定网格禁穿、接缝处理和减面预算。原有道具与角色检查继续可用。

[庄园实测与成本表](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcnVlpNwS4RaoqOYZvNmBFqNb) · [11 个机位的效果对照](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcnrZfcoztrW7Ls5YmNPKr5jf) · [下载 2K 素材库和离线 Skill](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcnXIhkaPEPn3qSoJTwOozAte) · [直接跑石路小样](#石路与枯枝小样)

[制作单模板](docs/asset-brief.md) · [制作与交付流程](docs/workflow.md) · [收音机和悟空实测](docs/cases.md) · [英式庄园混合制作](docs/hybrid-case.md) · [Skill 入口](GameAssetSkill/blender-game-asset/SKILL.md) · [检查器参数](GameAssetSkill/blender-game-asset/references/audit.md)

## 一次交付怎么走

```mermaid
flowchart LR
  A["玩法与参考图"] --> B["A–D 制作单"]
  B --> C["灰模与动作验证"]
  C --> D["建模、材质和同机位对照"]
  D --> E["导出并在空场景回读"]
  E --> F{"结构检查与人工复审"}
  F -->|需修改| C
  F -->|证据不足| G["补文件或补测"]
  G --> F
  F -->|当前阶段通过| H["引擎联调与设备实测"]
```

| 现在手里有什么 | 从这里开始 | 得到什么 |
| --- | --- | --- |
| 只有需求或原画 | [填写 A–D 制作单](docs/asset-brief.md)，可选用 [ComfyUI 图生 3D 模板](workflows/comfyui/) | 视觉约束、部件拆分、预算来源与验收动作 |
| 刚拿到 GLB | [快速检查](tools/check_glb.py) 或 [批量比较](tools/compare_glb.py) | 可编辑检查工程、视图与几何统计 |
| 有可交互道具或绑定工程 | [编写检查配方](GameAssetSkill/blender-game-asset/references/audit.md) | 尺寸与节点检查、独立位移、连续命中帧、同机位图片 |
| 已有灰模或场景要提升写实度 | [扫描件与 PBR 组装](GameAssetSkill/blender-game-asset/references/hybrid.md) | 可编辑副本、来源与配方、实例与贴图成本、回读报告 |
| 准备进入游戏 | [对照交付清单](docs/workflow.md#引擎交接) | 文件检查、人工判断与引擎实测三个独立结论 |

## 快速开始

检查器在 **Blender 5.3.0** 验证过，使用 Blender 自带的 Python 和 NumPy。下文在仓库根目录运行，示例采用 PowerShell。按本机安装位置调整 `$blender`。只使用来源可信的工程。

### 1. 没有模型也能跑测试

额外准备 Python 3.10 或更高版本来启动测试，使用标准库即可。若 Blender 已加入 PATH，可省略 `--blender` 参数。首次获取仓库可直接用 HTTPS。

```powershell
git clone https://github.com/zacharyzj/workflow_blender.git
Set-Location workflow_blender
```

已配置 SSH 时可用 `git@github.com:zacharyzj/workflow_blender.git`。已有仓库的用户在本地 `main` 分支确认 `git status -sb` 后运行 `git pull --ff-only origin main`。更新仓库后，个人技能目录仍需单独同步。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
python tests/smoke.py --blender $blender
if ($LASTEXITCODE -ne 0) { throw '原检查器测试失败' }
python tests/hybrid_smoke.py --blender $blender
if ($LASTEXITCODE -ne 0) { throw '混合制作测试失败' }
```

[冒烟测试](tests/smoke.py) 在临时目录创建三个按键、机壳和运动探针。它验证按键能否独立移动、反序能否被识别、分段相交能否被定位，以及部件缺失时是否返回“证据不足”。运行过程中会出现预期的失败案例。最后看到“冒烟测试通过”且进程退出码为 0，才表示四项行为符合预期。

[混合制作测试](tests/hybrid_smoke.py) 会在临时目录生成带 UV 的 GLB、分文件 glTF、毫米制基础工程和小贴图，检查素材库复用、单位、材质槽、实例、占位件替换、禁穿、减面接缝和预算。还会隐藏贴图后重新打开工程。两组测试都可离线运行。

### 2. 用自己的资产检查

将本地模型放到 `assets/`，或把下面的路径改为实际文件。支持 `.glb`、`.fbx` 和 `.blend`。每次使用**尚不存在的结果目录**。

```powershell
$audit = './GameAssetSkill/blender-game-asset/scripts/audit.py'
$run = @('--background', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1', '--python', $audit, '--')
& $blender @run './assets/asset.glb' './examples/inventory.json' './out/inspect-01'
Get-Content -Raw -Encoding utf8 './out/inspect-01/report.json' | ConvertFrom-Json | Select-Object -ExpandProperty inventory
```

空配方只盘点对象、尺寸、材质、三角面和 UV 层，返回“证据不足”符合预期。在 `inventory.items` 中确认对象名和分组后，复制[道具配方](GameAssetSkill/cases/radio.json)或[角色配方](GameAssetSkill/cases/wukong.json)，按项目调整尺寸、轴向、检查对象、帧段和机位。复跑示例见[两组案例](docs/cases.md)。

| 结果文件 | 怎么读 |
| --- | --- |
| `report.json` | 先确认退出码为 0，且 `complete`、`source_unchanged` 都为真。再看 `automated` 与每条 `checks`。 |
| `recipe.json` | 实际运行的参数。修正资产后用同一配方复查。 |
| `frames.csv` | 仅在逐帧检查时生成。空读数表示该项未测得，0 表示该帧未检出表面相交。 |
| `*.png` | 配置 `views` 后生成。打开图片核验目标区域、轮廓、材质和遮挡。 |

### 3. 把扫描件和 PBR 加到已有场景

#### 石路与枯枝小样

从[飞书第 10.4 节](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcnXIhkaPEPn3qSoJTwOozAte)下载 `Hawthorn_CC0_2K.zip`，解压到 `assets/`。确认 `assets/Hawthorn_CC0_2K/library.json` 存在。没有素材包时，第 1 步的两组测试仍能离线运行。

下面的[示例](examples/try_library.py)会新建 2 米见方的地面，按[布置单](examples/stone-branch.plan.json)取出石路 PBR 和一根扫描枯枝。只需 Blender 和素材库，无需庄园工程或个人 Skill 安装。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
$catalog = './assets/Hawthorn_CC0_2K/library.json'
& $blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python ./examples/try_library.py -- $catalog ./out/sample-01
if ($LASTEXITCODE -ne 0) { throw '样件制作失败' }
```

看到 `LIBRARY_SAMPLE_READY` 后打开 `out/sample-01/preview.png`。本版素材应取出 2 个条目、8 个文件，回读 6 张打包图像和 5,933 个新增三角面。可编辑副本和报告在 `out/sample-01/build/`。再次运行需换新目录。

#### 迁移到自己的工程

1. 用第 2 步盘点 `assets/Blockout.blend`，记下目标网格物体和原材质的准确名称。
2. 在浏览器打开 `assets/Hawthorn_CC0_2K/Library.html`。点材质填物体名和原材质名，点模型选子件，输入世界坐标、高度（米）和绕 Z 轴的角度。模型按包围盒底面中心定位。用 `avoid` 保护台阶、门扇等网格。
3. 每件点“加入布置单”，再点“查看布置单 → 保存 plan.json”，将文件放在 `assets/plan.json`。选件保存在当前页面，刷新前先下载。下列两个输出目录都要使用新路径。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
$tools = './GameAssetSkill/blender-game-asset/scripts'
$catalog = './assets/Hawthorn_CC0_2K/library.json'
$base = './assets/Blockout.blend'
$plan = './assets/plan.json'
$recipe = './out/inputs-01/recipe.json'
python "$tools/hybrid_library.py" list $catalog
if ($LASTEXITCODE -ne 0) { throw '素材库读取失败' }
python "$tools/hybrid_library.py" prepare $catalog $base $plan ./out/inputs-01
if ($LASTEXITCODE -ne 0) { throw '选件失败' }
python "$tools/hybrid_manifest.py" $base $recipe
if ($LASTEXITCODE -ne 0) { throw '素材检查失败' }
& $blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python "$tools/hybrid.py" -- $base $recipe ./out/hybrid-01
if ($LASTEXITCODE -ne 0) { throw '组装或回读失败' }
$r = Get-Content -Raw -Encoding utf8 ./out/hybrid-01/report.json | ConvertFrom-Json
$r | Select-Object base_unchanged,reopened,remaining_external_paths
$r.imported | Select-Object unique_triangles,placed_triangles,packed_image_bytes
```

`library.json` 管素材，`plan.json` 管新项目的目标和摆放，`prepare` 只复制所选模型与配套文件，并生成绑定当前基线散列的 `recipe.json`。已有完整配方时，将 `$recipe` 改为输入清单路径，从预检开始运行。

确认 `base_unchanged` 和 `reopened` 都为真，离线交付前逐项排查 `remaining_external_paths`。打开 `out/hybrid-01/hybrid.blend` 检查接地、朝向与材质。复跑保留 `inputs-01` 整个目录。详见[组装与排错](GameAssetSkill/blender-game-asset/references/hybrid.md)、[庄园精简配方](GameAssetSkill/cases/hawthorn.json)与[实测记录](docs/hybrid-case.md)。

### 4. 可选安装到 Codex

复制整个 [blender-game-asset](GameAssetSkill/blender-game-asset/) 目录到个人技能目录。以下命令保留已有安装。

```powershell
$homeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skills = Join-Path $homeDir 'skills'
New-Item -ItemType Directory -Force -Path $skills | Out-Null
$target = Join-Path $skills 'blender-game-asset'
if (Test-Path -LiteralPath $target) { throw '已有同名 Skill，请先比较版本。' }
Copy-Item -Recurse -LiteralPath './GameAssetSkill/blender-game-asset' -Destination $target -ErrorAction Stop
```

从旧版升级时，先比较改动，将原目录完整备份到 `skills` 目录以外，移出旧目录后再执行上面的复制命令。新版共 9 个文件，新增 `references/hybrid.md`、`scripts/hybrid.py`、`scripts/hybrid_library.py` 和 `scripts/hybrid_manifest.py`。在新对话中选择该 Skill，替换示例中的文件和项目要求。

> 用 $blender-game-asset 验收 assets/Radio_Buttons.glb。三个预设键从左到右编号，沿面板向内分别试压 2 mm，再复位。检查是否带动机身或其他键，给出同机位对照，并把需要进引擎实测的项目单列。

> 用 $blender-game-asset 在 assets/Blockout.blend 的副本上做混合制作。读取 out/inputs-01/recipe.json，保持门洞和通行宽度。分别生成只换 PBR、再加入扫描件、选定部件减面的版本，给出同机位原图、接地检查和预算差异。

检查个人安装的版本可以运行 `python tests/hybrid_smoke.py --blender $blender --skill $target`。

## 案例结论与范围

- **收音机**　旧版和新版同为 12,092 个三角面，只有新版的三个按键能分别试压。静态位移通过后，仍需实测抓取、回弹和调台联动。
- **悟空试装**　121 帧、4 组对象共 484 条记录。尾巴从第 115 帧与左护腕相交，从第 116 帧与左前臂相交。修正时要一起检查这两处。
- **[山楂庭庄园](docs/hybrid-case.md)**　5 套 PBR、11 组外部模型，1,289 处摆放。相同贴图下，轻量版比高细节版少 39.0% 的新增模型三角面，全场直接网格少 9.9%。引擎帧率待测。

仓库收录工作流、代码、文本模板与配方。原始工程、模型权重、贴图和渲染图单独管理。经授权可查看[飞书第 9 章的道具和角色实测](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcn2JLSb8LpT7gyeFARxaEdEc)，或在[第 10 章](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcnVlpNwS4RaoqOYZvNmBFqNb)下载庄园离线对照包和选材库。对照包只含图像、网页与记录，完整庄园工程另存。

[ComfyUI 模板](workflows/comfyui/)保留其[上游许可](workflows/comfyui/LICENSE)。模型权重、参考素材和团队自研代码的授权分别管理。
