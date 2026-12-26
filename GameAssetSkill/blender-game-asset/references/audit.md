# Blender 后台检查器

在 Blender 5.3 上验证过。检查器只依赖 Blender 随附的 Python、bpy、mathutils 和 NumPy。新建独立后台进程，禁用工程自动执行。只处理可信输入。以完成后退出的方式丢弃内存中的移动、灯光与相机，脚本不保存源工程。不要在正在工作的 Blender 编辑器中执行。

## 运行

在资产目录下调用。把三个位置参数依次换成源资产、UTF-8 JSON 配方、尚不存在的结果目录。相对路径从当前工作目录解析。PowerShell 示例使用默认个人技能目录，团队分发时把 $skill 指向解压目录。

~~~powershell
$skill = Join-Path $HOME '.codex/skills/blender-game-asset'
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
& $blender --background --factory-startup --disable-autoexec --threads 4 --python-exit-code 1 --python "$skill/scripts/audit.py" -- './asset.glb' './recipe.json' './check-01'
~~~

支持 .blend、.glb、.fbx。后两者读入全新场景。首次用 {} 取得对象名、分组、几何统计与回读尺寸。空配方没有验收标准，自动结论是“证据不足”。重新运行请选择新目录。

## 独立按压件

~~~json
{
  "size_mm": [160, 45, 80],
  "size_tol_mm": 0.1,
  "order": {"names":["Power","Mode","Next"],"axis":[1,0,0]},
  "press": [
    {"name":"Power","delta_mm":[0,1.2,0],"tolerance_mm":0.01,"panel":"Case","min_face_mm":0}
  ]
}
~~~

- 配方中的值只作演示。用项目的尺寸、按钮网格名、按入方向与试验行程替换。Blender 世界 X/Y/Z，毫米换算使用场景单位比例。正负方向先看模型。检查评估后的可见网格，按顶点索引比较，适合拓扑不变的刚性件。非独立网格、骨骼驱动与联动机构另选检查方式。
- 可选 order 依次投影每个可见网格的世界轴包围盒中心，要求沿 axis 严格递增。先按正视图确认方向。例如从 −Y 看向 +Y，画面上方为 +Z，则向右为 +X。缺名时不能确认顺序，另用 press 检查独立交互件是否存在。
- 每个 press 项以单个可见网格为目标，沿世界向量移动后，比较目标顶点、其他可见网格全部顶点及恢复状态。一个对象一个试验，缺名判为独立节点要求失败。tolerance_mm 默认 0.01，须小于行程。实测只说明可执行静态位移。
- 可选 panel 为机壳网格名。沿按压方向从键帽顶点均值所在的射线测两表面间距。适用于近似平行、外露、中心有实体的面板。若几何偏心、有孔或挡片，复查局部剖面。min_face_mm 仅约束压下后的最小突出量。接触对数仅供诊断。无可靠射线读数时保留缺口。
- size_mm 是世界轴包围盒，size_tol_mm 默认 0.1。可另给 max_triangles 或 require_uv 为 true，后者只检查网格是否存在 UV 层，不证明展开正确。数值需来自项目。可见网格不包含渲染隐藏对象、曲线、未实体化实例和隐藏碰撞体，不能据此断言整场预算达标。

## 逐帧禁穿

~~~json
{
  "forbid": {
    "frames": [20, 58],
    "pairs": [["mesh:Cape","part:Boot.L"],["mesh:Cape","mesh:Body"]]
  }
}
~~~

frames 是工程范围内的起止整数帧，含两端。mesh: 后为精确对象名。part: 沿对象和父链取第一个 fit_part 自定义值或 ANCHOR. 后缀。先查看 inventory.items 中的 part。每对必须无共享网格，且成员非空、帧间稳定。缺网格、对象组变化或无法求三角面时记缺失帧。只配置需求明确禁止相交的部件对。

在依赖图求值后将网格三角化，按世界坐标构造 BVH。逐帧记录表面三角形相交对数以及双方去重后的命中面数。不能用来测穿深、完全包裹、子帧碰撞或物理响应。命中后还要查看画面和接触规则，核实共面与设计接触。没有命中仅覆盖测过的帧和部件。

## 同机位图

可在顶层增加 views 数组。每个机位写不同的 name，使用英文、数字、下划线和连字符。相机位置等于 target 加 offset，均为 Blender 世界单位。透视用水平 fov_deg，正交用 "projection":"ORTHO" 和 ortho_scale。诊断图固定 AgX、三点棚灯与 Cycles CPU。original 保留表面材质，clay 统一替换为灰模。首轮用低样本，放大检查噪点前再提高。工程依赖缺失、原有灯光或游戏相机表现应单独复核。

~~~json
{
  "views": [{
    "name":"near","target":[0,0,0.04],"offset":[0.16,-0.31,0.08],
    "projection":"PERSP","fov_deg":40,"frames":[1],
    "modes":["original","clay"],"size":[720,560],"samples":4
  }]
}
~~~

## 读取结果

- 先检查退出码为 0、report.json 的 complete 和 source_unchanged 均为 true。退出码只表示脚本成功执行，不表示资产通过。出图中断时可能只有局部报告。核对源文件名、SHA-256、Blender 版本与 recipe.json。散列只覆盖输入主文件。
- automated 仅汇总对应配方的 checks。检查未列入的要求留给人工和引擎。按压误差为毫米。frames.csv 每个对象对每帧一行，空读数视为缺失，零为本帧未检出。intervals 为连续命中区间，peak_frame 为首次达到最大相交对数的帧。
- 打开 PNG 和回读件，交付时用一行一条记录“要求 / 当前版本与位置 / 观察值 / 影响 / 复测方式”。无法判断的项目明确写待验证。
