# 用扫描件和 PBR 改造游戏资产

适合已有灰模或可编辑工程的静态细节。参数化模型保留尺寸、枢轴与装配接口，外部网格补轮廓和视差，平面纹理由 PBR 提供。先确定最近使用距离和玩家能接触的部位，制作一块实尺样件。相机只看得到几个像素的裂隙通常不需要单独建模。

## 选料与验收

| 要解决的问题 | 优先做法 | 验收时看哪里 |
| --- | --- | --- |
| 门洞、台阶、轮轴或可操作按键 | 保留原节点、轴与行程，在外壳上补材质 | 原动作复位，通路宽度，碰撞代理 |
| 近景石雕、岩石或枯枝 | 核对扫描依据、原比例与底面，裁掉扫描残边，必要时重拓扑后烘焙 | 背面孔洞、漂浮、残留光影、剪影和 UV 缝 |
| 大片木料、铺地、土壤 | 先测一块的物理宽高，再调纹理方向和粗糙度 | 近看接缝，远看平铺，侧光看凹凸方向 |
| 重复植物和碎石 | 链接同一网格，混用不同原型，成组改变朝向、间距和尺度 | 透空边缘、背面、重复节奏、镜头和通路 |
| 已绑定角色、变形件、碰撞、驱动器 | 保持原骨架和拓扑约束，单独制作挂点或烘焙 | 继续执行[原检查流程](audit.md)，按风险帧复验 |

先看项目资产库。有外部需求时可从 [Poly Haven](https://polyhaven.com/models) 或 [ambientCG](https://ambientcg.com/) 选样，逐项打开来源和许可，区分素材、预览图和站点内容。保留作者、链接、许可版本、下载规格、使用范围和 SHA-256。确认可随工程打包、可在目标项目中使用，再将 `allow_pack` 设为真。能用来出图的素材不一定能随工程交付。将下载与组装分开，脚本只读本地文件。程序校验记录是否完整，授权判断需要人核对。

- 只把能够追溯采集方式的网格登记为 `scan`。单件说明、系列拍摄记录、第三方说明分开标注。扫描贴图、图生网格和手工建模须分开记。来源不明时按 `model` 登记，许可不明不打包。
- 颜色用 sRGB，粗糙度、金属度、法线、遮罩和高度用 Non-Color。使用切线空间 OpenGL 法线。DirectX 法线先正确转换绿色通道。单独的 ARM/ORM 包请先按作者说明拆通道，禁止直接接入单通道输入。导入模型保留 glTF 自带的通道解释。
- 有条件时先在中性光照下看 1 米样块和 1 米标尺。检查纹素密度、硬边与平铺范围。沿墙、坡面、细长木板和高频重复场景优先人工展开。下方的米制投影适合轴向和地面试样。
- 最终游戏件按平台另做 LOD、碰撞、光照 UV 和纹理压缩。高模减面前保存原件。薄叶、镂空件、硬边和接缝逐级检查，必要时重拓扑、烘焙法线或改为卡片。保留渲染副本与引擎版两套证据。

## 从本地素材库选件

[素材库脚本](../scripts/hybrid_library.py) 读取已校验的本地素材。它不联网，也不复制旧场景的摆放、替换、禁穿和减面设置。素材、清单和索引放在同一目录树，文件位置由索引所在目录决定。

- 已有 `library.json` 时直接列出条目。列表包含 ID、类型或扫描证据层级、许可、大小以及已使用的子件名。整件导入时子件名可以为空。
- 要把一个新项目积累的素材收进库，先校验基础工程和清单。使用 `index` 在输入清单旁新建索引，如 `python scripts/hybrid_library.py index $base $recipe D:/Project/library/library.json`。索引去掉项目绑定，但保留文件名、作者、说明与来源。交接前检查是否含内部链接或敏感信息。
- 在新项目中写 `plan.json`。每项写库中的 `id`，材质填 `targets`，模型填 `placements`。可选字段见后文。材质可以按新项目覆盖 `tile_m` 和适用的 `bump_m`。非 CC0 条目不沿用旧项目的打包确认，请根据新项目的授权重新填写 `allow_pack` 与 `rights_note`。不支持相应权利时不要选取。
- `prepare` 会重新计算新基础工程的 SHA-256，校验素材散列，只复制已选文件和必要附件，另存标准的 `recipe.json`。输出目录须是新路径。若命令以错误退出，修正后换新目录复跑。始终使用可信的本地库。

下面以庄园素材库为例，在其他工程使用时替换 `Courtyard`、`Gravel`、`Porch` 和坐标。

```json
{
  "assets": [
    {"id": "cobblestone_floor_06", "targets": [
      {"objects":["Courtyard"], "materials":["Gravel"], "mapping":"box_m"}
    ]},
    {"id": "dry_branches_medium_01", "placements": [
      {"at_m":[2.5,-1,0], "height_m":0.24, "yaw_deg":57, "part":"dry_branches_medium_01_a"}
    ], "avoid":["Porch"]}
  ]
}
```

```powershell
$index = 'D:/Library/library.json'
$base = 'D:/Project/Blockout.blend'
python scripts/hybrid_library.py list $index
python scripts/hybrid_library.py prepare $index $base D:/Project/plan.json D:/Project/inputs-01
if ($LASTEXITCODE -ne 0) { throw '选件失败' }
$recipe = 'D:/Project/inputs-01/recipe.json'
```

使用这个 `$base` 和 `$recipe` 调用下节的组装命令。

## 在副本上组装

只使用可信的本地工程和静态 glTF 2.0 资产。先用[空配方盘点](audit.md)确认对象名和槽位。基础工程在副本中工作，原文件不写入。外部链接沿用原工程的依赖方式，需要离线交付时先处理基础工程的外链。下例在含 `SKILL.md` 的目录运行。确保脚本和 JSON 为 UTF-8。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
$base = 'D:/Project/Blockout.blend'
$recipe = 'D:/Project/library/recipe.json'
$out = 'D:/Project/versions/pass-01'
(Get-FileHash -Algorithm SHA256 -LiteralPath $base).Hash.ToLowerInvariant()
python scripts/hybrid_manifest.py $base $recipe
if ($LASTEXITCODE -ne 0) { throw '素材清单未通过' }
& $blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/hybrid.py -- $base $recipe $out
if ($LASTEXITCODE -ne 0) { throw '检查日志并使用新目录重跑' }
```

第一条 Python 预检可单独运行，需 Python 3.10 以上。Blender 组装也会在读取工程前执行预检。不要在正在编辑的 Blender 会话中运行。输出目录须尚不存在。

## 清单示例

示例中的文件名、来源、授权和散列是占位，全部替换为实测值。只换材质可以删去第二项。只布景可以删去第一项。文件用清单所在目录以下的相对路径和正斜杠，禁止父目录、网址及跨目录符号链接。文件散列用小写十六进制 SHA-256。

```json
{
  "schema": 1,
  "base_sha256": "<基础工程 SHA-256>",
  "assets": [
    {
      "id": "pavers",
      "kind": "pbr",
      "source": "<资产页>",
      "author": "<作者>",
      "license": "CC0-1.0",
      "license_ref": "<许可页>",
      "allow_pack": false,
      "sha256": {
        "p/base.jpg": "<散列>",
        "p/rough.jpg": "<散列>",
        "p/normal_gl.jpg": "<散列>"
      },
      "maps": {"base_color":"p/base.jpg","roughness":"p/rough.jpg","normal_gl":"p/normal_gl.jpg"},
      "tile_m": [2, 2],
      "targets": [
        {"objects":["Courtyard"],"materials":["OldPath"],"mapping":"box_m","normal_strength":0.85}
      ]
    },
    {
      "id": "bank_rock",
      "kind": "scan",
      "source": "<资产页>",
      "author": "<作者>",
      "license": "CC0-1.0",
      "license_ref": "<许可页>",
      "allow_pack": false,
      "scan_evidence": {"scope":"asset","ref":"<拍摄说明>","note":"<采集依据>"},
      "file": "bank/rock.glb",
      "sha256": {"bank/rock.glb":"<散列>"},
      "placements": [
        {"at_m":[2,-1,-0.08],"height_m":0.68,"yaw_deg":18},
        {"at_m":[3.2,-0.9,-0.13],"height_m":0.44,"yaw_deg":117}
      ]
    }
  ]
}
```

### 字段和边界

- `id` 在本次运行中唯一，用 1 到 36 个英文字母、数字、下划线或短横线。非 CC0 素材需补 `rights_note` 写明许可范围及标注要求。扫描证据 `scope` 分 `asset`、`collection`、`third_party`。普通 `model` 无需 `scan_evidence`。
- `sha256` 必须覆盖实际使用的所有文件。外置 `.gltf` 包括它引用的 `.bin` 和图像。内嵌资源计入父文件散列。使用独立 glTF 包，避免同名材质与节点。动画、蒙皮或形态键网格改走角色或装配流程。
- `at_m` 是世界坐标，采用旋转前组合包围盒的底面中心。给定 `height_m` 按指定高度统一缩放，或用 `scale` 相对缩放，默认使用原比例。绕 Z 轴转 `yaw_deg` 度。整件保留各零件相对位置。只选一件时写入 `part`，值为导入后精确的网格对象名。脚本复用同一源网格，不自动贴地或纠正朝向。
- 可选 `opacity` 如 `{"Leaves":"plant/opacity.png"}`，以材质名对应额外的白实黑透遮罩，必须同样计入散列。仅适合单一 Principled 和默认 UV。对带透明模式的 JPG 叶片验证实际透明像素，不能只看材质模式。若颜色、法线和遮罩的 UV 或采样方式不同，先在源资产里对齐。
- `targets` 中每个对象必须有列出的所有材质。按对象覆盖槽位，不修改其他对象的材质。已有 UV 用 `"mapping":"uv","uv_layer":"UVMap"`，此时沿用原 UV 尺度。`box_m` 在当前姿态按世界主轴投影，`tile_m` 是贴图实际覆盖宽高。可加 `rotate_deg` 和 `offset_uv`。它创建独立的 `Hybrid_m` 层。共享网格按需分离，避免对成片树木或联动部件批量使用。原 UV 与活动层需复核。
- 可选 `normal_strength` 与线性 RGB 乘数 `tint`。可添加独立的 `metallic` 和 `height` 贴图。用高度时在资产层写入 `bump_m` 表示凹凸距离，轮廓不会变化。单材质目标可用 `blend_below_m`，如 `[-0.23,-0.04]`，低处使用新材质，高处保留原节点，中间按世界高度过渡。着色器混合、凹凸和调色在导出前需烘焙或在引擎重建，回读要比较参数与通道。
- 只在明确替换静态占位件时提供 `replace`，如 `[{"object":"Pool","materials":["Proxy"],"faces":48,"bounds_m":[-1,-1,-0.5,1,1,0.8]}]`。先量原始多边形数和可选世界范围。只有范围内整块断开的网格岛可以移除。整物体替换会留下空的装配节点。拒绝带权重、骨骼、形态键、约束和复杂修改器的替换对象。绑定在同一静态空物体下的替换件保留其装配关系。提前排除被脚本、物理或玩法引用的几何。
- 可选 `avoid` 如 `["Porch | steps","Door"]`，按基础工程中的网格物体名指定禁止相交的对象。每个新增实例都会先用世界包围盒筛选，再检查当前帧求值后的三角面是否相交。相交立即停止并列出物体名。保存前后都检查，记录在 `clearance`。不要把允许根系穿入的土壤、支撑接触面放入本表。透明处也计入叶片网格。检查不覆盖完整包裹、实例化几何、连续动作或引擎碰撞。
- 可选 `simplify` 如 `{"Rock_03":0.35}`。按确切网格对象名给出 0 到 1 之间的目标保留比例。在链接复制前对外部模型应用一次折叠减面，实际结果看 `simplified`。未指定部件保留原网格。它不会自动烘焙或生成多级切换。
  - glTF 常因 UV 或硬法线拆分顶点，直接折叠可能让两侧各自移动。指定的部件先复制网格，按局部坐标不超过 0.000001、导入变换下约 1 微米以内的容差合并重合顶点，保留面角 UV，再减面。检查 `raw`、`stitched` 和 `output`。焊接丢面、异常边或减面后边界边与异常顶点数量增加时会停止。提高保留比例或从 `simplify` 移除此件，勿跳过错误。
  - 薄片和故意分开的重合面先人工检查。开放叶片可能已有边界和多扇顶点，计数相同也可能改变局部结构。用相同灯光近拍高模与轻量件，检查接缝、硬边和高光。GLB 回读时在临时副本合并同位置顶点再测边界。尺寸和总面数对得上也可能有裂缝。
- 项目有预算时，可在顶层 `limits` 指定 `unique_triangles`、`placed_triangles`、`materials`、`packed_image_bytes` 的整数上限。只统计引入的模型网格、材质和打包贴图，不扣除替换量。超限不保存。贴图字节为压缩文件大小。全场 `before/after` 统计直接网格数据，未求值修改器、几何节点、集合实例或遮挡。另做实际引擎性能采样。

## 对照和交接

组装脚本把一份清单写入 Blender 的文本数据块，名称见 `report.json` 的 `embedded_recipe`。交付前先移除清单里的隐私或内部凭证，打包的工程也会包含这些字段。

厘米或毫米制的工程要用已知尺寸的样件校验导出器。在 Blender 5.3 的一次厘米制静态测试中，GLB 回读尺寸被放大了 100 倍。可以在独立静态副本上把单位比例换算到根节点变换并把场景单位比例设为 1，再回读世界坐标和包围盒。不要直接对绑定、驱动或已补偿单位的项目重复缩放。

先开 `report.json`，核对 `base_unchanged`、`reopened`、散列和 `remaining_external_paths`。打开 `hybrid.blend` 检查位置、材质和相对尺寸，保留 `recipe.json`。报告旁的配方是存档，重跑时须连同相对路径素材放回原清单结构。用独立 Blender 进程重开导出文件，验证尺寸、三角面、UV、颜色因子、法线、粗糙度与透明通道。存档只证明文件检查范围。

锁定基线文件、原有光源、HDRI、相机变换、焦距、曝光、色彩管理、随机种子、分辨率和采样。A 为基线，B 仅材质，C 在 B 上换入或增加模型，D 仅降低新增模型细节。B、C、D 都从同一个 A 构建。全景检查构图和重复，常用视角检查玩法，近景查根部、边缘与接缝。保留退化案例，并写清变更、耗时口径、预算以及引擎未测项。
