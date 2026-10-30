# C1 原始证据存档

这些文件与 `.runtime/w7-c1/` 的原始结果字节相同，SHA在manifest.json。C1提交只包含复核报告，本存档随C2提交，便于独立核对。

probe.py.txt、run_modes.py.txt是原验证脚本的字节存档，不能在本目录直接运行：原脚本按所在目录推导仓库根。复跑时复制probe.py.txt为新的 `.runtime/<新目录>/probe.py`，用仓库解释器加-B运行；参数compare/ocr/structure/rapid/table/lean/lean2，输出拒绝覆盖。模型/临时补充包路径仍须按本机现状检查，不复跑Yuki会覆盖原结果的脚本。本轮产品复现优先用scripts/w7_ocr_benchmark.py；初始化与预测、旧匹配误差与标准CER分列。

所有图像是现有文字PDF渲染，不是真扫描。日志无模型权重、密钥或认证cookie；没有将整个模型缓存复制进Git。
