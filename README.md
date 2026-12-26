# Blender 游戏资产工作流

从玩家能做的动作出发，把需求整理成制作单，在 Blender 里制作与回读资产，再用可复跑的检查定位交互和穿模问题。适用于交互道具、可动画角色和模块化场景。

**[飞书完整文档｜AI 辅助 3D 建模与渲染工作流](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc)**　含视频拆解、工具选型、流程白板和实测图。访问权限沿用飞书设置。

[制作单模板](docs/asset-brief.md) · [制作与交付流程](docs/workflow.md) · [收音机和悟空实测](docs/cases.md) · [Skill 入口](GameAssetSkill/blender-game-asset/SKILL.md) · [检查器参数](GameAssetSkill/blender-game-asset/references/audit.md)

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
| 准备进入游戏 | [对照交付清单](docs/workflow.md#引擎交接) | 文件检查、人工判断与引擎实测三个独立结论 |

## 快速开始

检查器在 **Blender 5.3.0** 验证过，使用 Blender 自带的 Python 和 NumPy。下文在仓库根目录运行，示例采用 PowerShell。按本机安装位置调整 `$blender`。只使用来源可信的工程。

### 1. 没有模型也能跑测试

额外准备一个可执行的 Python 3 来启动测试，使用标准库即可。若 Blender 已加入 PATH，可省略 `--blender` 参数。

```powershell
git clone git@github.com:zacharyzj/workflow_blender.git
Set-Location workflow_blender
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
python tests/smoke.py --blender $blender
```

[冒烟测试](tests/smoke.py) 在临时目录创建三个按键、机壳和运动探针。它验证按键能否独立移动、反序能否被识别、分段相交能否被定位，以及部件缺失时是否返回“证据不足”。运行过程中会出现预期的失败案例。最后看到“冒烟测试通过”且进程退出码为 0，才表示四项行为符合预期。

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

### 3. 可选安装到 Codex

复制整个 [blender-game-asset](GameAssetSkill/blender-game-asset/) 目录到个人技能目录。以下命令保留已有安装。

```powershell
$homeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skills = Join-Path $homeDir 'skills'
New-Item -ItemType Directory -Force -Path $skills | Out-Null
$target = Join-Path $skills 'blender-game-asset'
if (Test-Path -LiteralPath $target) { throw '已有同名 Skill，请先比较版本。' }
Copy-Item -Recurse -LiteralPath './GameAssetSkill/blender-game-asset' -Destination $target
```

在能识别该 Skill 的对话中输入以下示例，替换文件和项目要求。

> 用 $blender-game-asset 验收 assets/Radio_Buttons.glb。三个预设键从左到右编号，沿面板向内分别试压 2 mm，再复位。检查是否带动机身或其他键，给出同机位对照，并把需要进引擎实测的项目单列。

## 案例结论与范围

- **收音机**　旧版和新版同为 12,092 个三角面，只有新版的三个按键能分别试压。静态位移通过后，仍需实测抓取、回弹和调台联动。
- **悟空试装**　121 帧、4 组对象共 484 条记录。尾巴从第 115 帧与左护腕相交，从第 116 帧与左前臂相交。修正时要一起检查这两处。

仓库只收录工作流、代码、文本模板与配方。原始资产、角色试装工程、模型权重、渲染图和本地报告留在项目素材库。查看 [飞书第 9 章的实测对照与附件](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcn2JLSb8LpT7gyeFARxaEdEc) 需要相应访问权限。

[ComfyUI 模板](workflows/comfyui/)保留其[上游许可](workflows/comfyui/LICENSE)。模型权重、参考素材和团队自研代码的授权分别管理。
