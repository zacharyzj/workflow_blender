# 收音机与悟空试装的验收记录

以下为 Blender 5.3.0 上的历史实测。项目模型未随仓库分发。没有原件时，可用[合成场景测试](../tests/smoke.py)检查脚本行为。项目成员可访问[飞书对照图和结果包](https://my.feishu.cn/wiki/VgDbwC6FDiQwZskdR2hcWDbenuc#doxcn2JLSb8LpT7gyeFARxaEdEc)。

## 环境与输入

在仓库根目录准备 `assets/`。如需复现完全相同的测量，先核对输入文件的 SHA-256 前 12 位。不同版本应另存报告，避免混用记录。

| 文件 | 摘要前缀 | 配方 |
| --- | --- | --- |
| Radio_C.glb | `b192b4e69b7c` | [收音机](../GameAssetSkill/cases/radio.json) |
| Radio_Buttons.glb | `6b5e6b195fdc` | [收音机](../GameAssetSkill/cases/radio.json) |
| motion_tests.blend | `247f83876d22` | [悟空试装](../GameAssetSkill/cases/wukong.json) |

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
$audit = './GameAssetSkill/blender-game-asset/scripts/audit.py'
$run = @('--background','--factory-startup','--disable-autoexec','--threads','4','--python-exit-code','1','--python',$audit,'--')
$cases = './GameAssetSkill/cases'
& $blender @run './assets/Radio_C.glb' "$cases/radio.json" './out/radio-old'
& $blender @run './assets/Radio_Buttons.glb' "$cases/radio.json" './out/radio-new'
& $blender @run './assets/motion_tests.blend' "$cases/wukong.json" './out/wukong'
```

每次运行选新输出目录。只核实几何时可在配方副本里去掉 `views`，此时没有图片可供视觉验收。

## 收音机 · 能否从外观推断交互结构

将两版 GLB 放到同一透视机位，固定照明、35° 水平视场角和 720 × 560 分辨率。原材质图共 403,200 个像素，仅 102 个像素不同，8 位 RGB 单通道最大差异为 1。换用其他渲染环境时，像素差异可能变化。

| 验收项 | 旧版 C | 新版 |
| --- | --- | --- |
| 约 240 × 90.5 × 199 mm，容差 0.1 mm | 通过 | 通过 |
| 三角面 / 材质 | 12,092 / 7 | 12,092 / 7 |
| 网格节点 / glTF 图元 | 4 / 14 | 7 / 16 |
| 三个键从左到右独立编号 | 键面均属于 Body | Btn_01、02、03 的中心 X 分别为 39、62.5、86 mm |
| 向世界 +Y 逐键试移 2 mm | 缺独立节点，无法试压 | 键面突出量从 5.55 降为 3.55 mm，其余网格漂移和复位误差为 0 mm |
| 结论 | 需修改 | 通过静态结构检查，可做交互联调 |

2 mm 是试验行程。按键后部允许与机壳嵌合，因此检查独立位移、最小突出量和复位。两版均无动画，脚本恢复变换不能证明松开输入后能自动回弹。还需验证抓取、调谐联动、命中区域和实际开销。

## 悟空 · 首次穿入和峰值在哪一帧

保留试装工程极限姿势。对每个整数帧求值变形后的可见网格，转换到世界坐标，检查 Tail 与四组网格的表面三角形。第 1–121 帧共 484 条有效记录。

| 对照部件 | 网格数 | 命中帧 | 首次相交面片对数 | 峰值 |
| --- | ---: | --- | ---: | --- |
| 左护腕 Bracer.L | 11 | 115–121 | 270 | 第 121 帧，786 对 |
| 身体 Body | 1 | 116–121 | 18 | 第 119 帧，86 对 |
| 裙甲 Skirt | 29 | 无 | 0 | 0 |
| 左袖 Sleeve.L | 7 | 无 | 0 | 0 |

隔离装备后，身体的命中位置可定位到左前臂。第 121 帧仍有相交，结束时刻未知。独立复扫第 112–121 帧，40 条读数与全程记录逐行一致。面片对数不能解释穿入深度或独立缺陷数量，检测也未覆盖子帧和游戏物理。

**返修入口**　从第 114→115 帧调整尾链路径，保留甩尾幅度，复扫四组对象。再把修正版导出，回读并核验游戏动作。此处记录的是原工程问题，未改动绑定。

## 两项专门设计的反例

```powershell
& $blender @run './assets/Radio_Buttons.glb' "$cases/reversed.json" './out/control-order'
& $blender @run './assets/motion_tests.blend' "$cases/missing.json" './out/control-missing'
```

- [反写键序](../GameAssetSkill/cases/reversed.json)时，中心 X 变为 86、62.5、39 mm，未沿 +X 递增。预期为“需修改”。
- [指定不存在的护腕分组](../GameAssetSkill/cases/missing.json)时，十帧都没有有效样本。预期为“证据不足”，CSV 对应读数应为空。
