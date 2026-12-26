# 可选路线 · 从参考图到 GLB

这里保留 [ComfyUI 官方工作流模板](https://github.com/Comfy-Org/workflow_templates/tree/main/templates)的三份 JSON 和[上游 MIT 许可](LICENSE)。仓库不含 ComfyUI、输入图片或模型权重。主检查器和冒烟测试可以单独运行。

| 已有输入 | 导入 ComfyUI 的文件 | 模板引用的权重文件 |
| --- | --- | --- |
| 单张图 | [Hunyuan3D 2.0](3d_hunyuan3d_image_to_model.json) | `hunyuan3d-dit-v2_fp16.safetensors` |
| 同一造型的正、左、背、右视图 | [Hunyuan3D 2.0 多视图](3d_hunyuan3d_multiview_to_model.json) | `hunyuan3d-dit-v2-mv_fp16.safetensors` |
| 单图对照实验 | [Hunyuan3D 2.1](3d_hunyuan3d-v2.1.json) | `hunyuan_3d_v2.1.safetensors` |

1. 选择一个模板，按模板说明准备对应权重，替换每个 LoadImage 节点的示例图片。多视图保持比例、服装和姿势一致。
2. 尽量保留轮廓并留出裁切余量。生成后保存输入版本、随机种子和输出 GLB，便于比较。
3. 用[单件检查工具](../../tools/check_glb.py)检查白模正面、斜侧和背面。图中不可见的区域需要另行确认。把图生网格当作初稿，再按[制作规则](../../docs/workflow.md)处理拓扑、材质、UV、绑定或可动件。

本仓库校验了 JSON 格式和输入引用，未用这三份模板执行模型推理。模板许可、权重许可与输入图授权各有适用范围，使用前请分别查看 [2.0 权重说明](https://huggingface.co/tencent/Hunyuan3D-2)和 [2.1 权重说明](https://huggingface.co/tencent/Hunyuan3D-2.1)。
