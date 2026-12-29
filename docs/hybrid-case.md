# 英式庄园的混合制作实测

以已经过一轮写实调整的山楂庭庄园为基线。它已有石墙纹理、4K 实景天空、独立窗洞和程序化庭园。保留建筑结构、照明和通行路线，分别试验换材质、加入外部网格和选择性减面。下文的 A–D 是四份工程的编号。

[飞书图文实测](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcnVlpNwS4RaoqOYZvNmBFqNb) · [原图和离线对照包](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcnrZfcoztrW7Ls5YmNPKr5jf) · [2K 素材库与离线 Skill](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcnXIhkaPEPn3qSoJTwOozAte) · [两件素材的小样](../README.md#石路与枯枝小样)

日常编辑从 D 开始。只换铺装、木作和湿土用 B，池岸或狮首特写可回到 C。飞书附件需有文档访问权限，Git 仓库不包含场景、贴图和渲染图。

## 哪些变化值得做

| 视角 | 观察 | 下次优先做什么 |
| --- | --- | --- |
| 池岸近景 | 原圆石和条状草叶相交，水线齐整。岩体有了高低和转折，石缝能看到枯枝与倒影。后方草坪略平。 | 给玩家靠得近的水边分配立体细节。湿土按岸高过渡，水边留空隙。 |
| 林荫道与喷泉 | 单换 PBR 就能看清石缝和斜光下的明暗，低角度仍可见地面是平的。旧碎石片在铺装上显得突兀。 | 大面先按实尺投射。清除旧路面的散落代理。需要真侧面时再补实体边石。 |
| 门廊与茶座 | 木门用深色橡木，桌面使用较浅的同类纹理。狮首在台阶近景有清楚的鼻梁、鬃毛和遮挡。攀缘玫瑰近看仍有折面。 | 近处按剪影挑模型，保留门洞、台阶和主要装配关系。 |
| 鸟瞰和庭院全景 | 屋顶、窗洞与庭院格局未变，石路能改变画面的大块颜色，狮首和枯枝在远景占比小。 | 远景优先材质和大轮廓，近景模型按区域装载。 |

## 对照方式

用 Blender 5.3.0 在独立进程里分别打开四份已保存的文件。B、C、D 均从同一个 A 构建。保留原来 19 台相机和几何节点，选择 6 个既有视角，再在渲染进程加 5 个诊断视角。各版本同一视角固定相机矩阵、焦距、分辨率、采样、光源、HDRI、曝光、AgX 和 Cycles 种子 41489。

| 版本 | 修改 | 独立三角面 | 按摆放展开的三角面 | 内嵌图像 | 工程大小 |
| --- | --- | ---: | ---: | ---: | ---: |
| A 原写实版 | 原文件副本 | 2,500,442 | 13,136,398 | 12 | 111.1 MiB |
| B 仅材质 | 5 套 2K PBR，覆盖 13 个物体的 15 个材质槽 | 2,500,442 | 13,136,398 | 27 | 149.4 MiB |
| C 混合高细节 | 在 B 的基础上替换占位几何并布景 | 2,908,441 | 17,448,170 | 70 | 226.3 MiB |
| D 混合轻量 | 对 20 个指定部件先处理接缝再减面 | 2,646,485 | 15,715,811 | 70 | 217.9 MiB |

独立网格只算一次，按摆放展开则重复计入每个直接网格物体。两个口径都不含几何节点生成、修改器、遮挡和引擎剔除。B 的几何与 A 一致。C 和 D 共用 37 个新增网格，摆放 1,289 次，共 1,295 个物体。其中两盆植物各含四个部件。移除的旧几何共 124,607 个三角面。

D 将新增模型从 4,436,379 个三角面降到 2,704,020 个，减少 **39.0%**。全场直接网格减少 **9.9%**。两个版本都保留约 154.5 MiB 的内嵌图像文件。D 的全场三角面仍比 A 多约 19.6%。这是离线几何成本，仍需在引擎内验证 LOD、贴图驻留、植被透明叠绘和帧耗时。

## 按镜头读差异

从飞书下载 `Hawthorn_Compare.zip` 并完整解压。打开 `Overview.html` 并排看图，打开 `Compare.html` 拖动分界线，按 J / K 换机位，数字 1 至 5 切换版本组合。可以放大到两倍，或点“左侧原图”和“右侧原图”查看 PNG。包中含 11 个机位、44 张原图与对应统计，无需安装 Blender。

| 机位 | A → B 材质 | B → C 模型 | C → D 减面 | 观察重点 |
| --- | ---: | ---: | ---: | --- |
| 庭院全景 | 7.99% | 1.27% | 0.05% | 主路色块和花境轮廓 |
| 喷泉近景 | 54.09% | 1.49% | &lt; 0.01% | 石缝法线、旧路面的碎石残片 |
| 池岸特写 | 5.08% | 39.02% | 3.60% | 水线、苔石轮廓和倒影 |
| 狮首特写 | 0.15% | 12.89% | 2.62% | 鼻梁高光、鬃毛与底座 |

表中是同位置 RGB 任一通道相差至少 12 个灰阶的像素占比，按最终 8 位 PNG 计算。采样、降噪和间接光均会影响结果。用差分选择检查区域，写实程度仍需看图。所有镜头和五种组合见对照包内 `reports/pixel_deltas.json`。

## 实测中发现的三个问题

1. **叶片发实**。有的 glTF 将颜色放在 JPG 中，单靠材质的透明模式无法恢复叶缘。补入对应灰度遮罩后导出 GLB，再读回七套透明材质，检查实际 RGBA 数据和 Alpha 接线。
2. **苔石减面产生黑缝**。原 glTF 在法线或 UV 接缝处拆点。直接减面后，一块苔石即使在副本中合并同位置顶点仍有 850 条开放边。把合并提前到减面前并保留面角 UV 后，该样件开放边归零。另有一款苔石、盆内碎石和一组花草焊接后会丢面或出现异常边，保留原精度。回读导出的 20 个减面部件并比较边界与异常顶点计数，仍需看近景。
3. **通路抽样漏掉了台阶侧面的穿插**。9 株花草碰到台阶侧石，7 株碰到石花盆组件，1 株碰到温室门槛。重新摆放并缩小其中一株后，用 `avoid` 对 1,225 个新增植物、盆栽和枯枝物体检查 29 个指定场景网格，保存前后都没有检出三角面相交。透明区域仍按叶片网格计算。检查未覆盖所有物体间的两两相交或完全包裹。

地表用三条路线，每条取中线与两侧进行射线检查，共 1,653 个采样点。未发现新增模型占路。主路清理旧碎石片后 18 个采样点降低，最大约 6.63 毫米。温室和西池采样高度一致。射线属于几何抽样，角色胶囊体、导航网格和物理碰撞还需引擎验证。

## 采集证据和授权

本次引入 5 套独立 PBR、11 组模型包。下载的素材采用 [Poly Haven 的 CC0 许可](https://polyhaven.com/license)。模型按可查的依据区分。

- [枯枝](https://polyhaven.com/a/dry_branches_medium_01)由 Rico Cilliers 制作，单件页面注明摄影测量采集。
- [岩体](https://polyhaven.com/a/namaqualand_boulder_06)有[系列拍摄记录](https://blog.polyhaven.com/namaqualand/)，缺少这一件的独立采集日志。
- [狮首](https://polyhaven.com/a/lion_head)由 Tina 制作，扫描说明来自 [SculptForge 的第三方署名](https://sculptforge.app/press.html)。
- 其余 8 组按普通模型登记。程序只校验记录完整性与文件散列，使用范围由制作人核实。

## 在自己的项目复用

先按[混合制作说明](../GameAssetSkill/blender-game-asset/references/hybrid.md)盘点对象、材质和真实尺寸。没有庄园资产时，用 `python tests/hybrid_smoke.py --blender $blender` 生成离线测试件，验证安装和组装流程。

**只有离线素材库时**，运行 [README 的石路小样](../README.md#石路与枯枝小样)，或用 `Library.html` 手动重建[同一份布置单](../examples/stone-branch.plan.json)。庭院铺石选 `Courtyard` 和原材质 `Gravel`，枯枝选 `dry_branches_medium_01_a`，位置填 0、0、0 米，高度填 0.248 米，朝向填 57 度。小样会生成满足这些名称的 `Base.blend`。自己的工程需要替换名称和坐标。

**已有庄园基线时**，可以复测实际步道和池边的 11 处枯枝。

[庄园精简配方](../GameAssetSkill/cases/hawthorn.json)保留一套 [Cobblestone Floor 06](https://polyhaven.com/a/cobblestone_floor_06) 的 2K 颜色、粗糙度与 OpenGL 法线，以及一组 2K glTF 枯枝及其附件。配方使用本案例的基础工程散列、材质名和坐标。不同项目需要重新测量并替换这些字段。请把配方复制到素材库根目录，按配方列出的相对路径放好 8 个文件。不要为绕过报错直接更新文件散列。

[素材库工具](../GameAssetSkill/blender-game-asset/scripts/hybrid_library.py) 可以从本地库里只取项目所需的文件，生成带散列和来源的配方。庄园包内的 `source/inputs/library.json` 是选件索引，`mini-plan.json` 是精简版的布置单。

在其他项目中可直接打开庄园包的 `source/inputs/Library.html` 或独立素材包根目录的 `Library.html`。点选样件，材质填写目标物体名和原材质名，模型填写世界坐标、朝向与高度。保存 `plan.json`，使用新工程的路径替换下方基础工程和布置单。选件页只在本机生成参数，文件不会上传。

**持有完整庄园交付包时**，在含 `A/` 和 `source/` 的根目录用以下命令复测。此路径需要完整的本地工程，飞书的对照包和素材库可独立使用。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
$tool = './source/blender-game-asset/scripts/hybrid.py'
$library = './source/blender-game-asset/scripts/hybrid_library.py'
python $library prepare './source/inputs/library.json' './A/Hawthorn_Daylight.blend' './source/inputs/mini-plan.json' '../hawthorn-inputs'
if ($LASTEXITCODE -ne 0) { throw '提取文件失败' }
& $blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python $tool -- './A/Hawthorn_Daylight.blend' '../hawthorn-inputs/recipe.json' '../hawthorn-mini'
if ($LASTEXITCODE -ne 0) { throw '精简版复测失败' }
python ./source/reproduce.py --blender $blender --dest '../hawthorn-replay'
```

完整复跑默认校验四版组装、路线、接缝和两件 GLB。需要重新出图时改用新目录并附加 `--render`。两份 GLB 分别覆盖轻量版新增布景和石路。混合地表、木材调色与原有建筑需按目标引擎烘焙或重建。
