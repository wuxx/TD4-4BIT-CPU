# TD4 复刻版验证与仿真

本目录保存与嘉立创 EDA 工程同一设计基线的验证资料。Gerber、BOM、坐标文件和完整工程备份已导出到 `../manufacturing/`，并通过 `verification.json` 的文件级校验。

## 验收关卡

1. 原理图 ERC 无未解释错误，电源、时钟、复位与所有未使用输入均有明确状态。
2. 原理图网表与 PCB 网表逐网络一致；所有网络均完成布线，无飞线、无孤立铜皮。
3. PCB 制造 DRC 全部通过；剩余警告必须逐条记录原因，不能笼统忽略。
4. 时钟振荡、手动单步、复位上电波形通过模拟或实测验证。
5. TD4 指令级仿真覆盖寄存器、进位、条件跳转、输入、输出和程序计数器回绕。
6. 首板完成限流上电、静态电流、时钟、复位、总线与示例程序实测。

## 仿真层次

- `debugger/`：与复刻 PCB 外观、器件、引脚和网络对应的实板级 HTML 模拟器，可单步、断点、查看电平并导出 VCD 波形。
- `native/`：嘉立创 EDA 原生 Ngspice 网表及日志（若元件模型完整）。
- `timing/`：时钟、复位和按键整形等模拟时序子电路。
- `digital/`：与 TD4 逻辑和 ROM 编码一致的数字功能仿真及自动测试。
- `reports/`：网表对比、覆盖率和验收结果。

## 当前限制

- 嘉立创物理 PCB 的 Connection Error 与 Clearance Error 均为 0，PCB 信息文件报告 222 个网络、未布线 0。
- 嘉立创已完成 `Import Changes` 同步；重新打开 PCB 后连续三次严格 DRC 均为 0。独立原理图—PCB 对照为 825/825、网络差异 0，生产网表为 198 元件、825 焊盘、222 网络。
- 原理图严格检查汇总为 0 个 error、9 个 warn；当前 API 版本只返回数量，未返回警告明细。
- 74HC 系列器件没有可直接导出的 Ngspice 宏模型，因此用指令级数字仿真与 RC/阈值包络模型交叉验证；首板仍需示波器实测时钟、复位和手动单步波形。
- 原板照片用于几何与外观复核。自动布线完成后已由嘉立创重新执行连接、间距与生产资料检查。

## 运行验证

在仓库根目录执行：

```powershell
python easyeda/TD4-v1.3-REPLICA/simulation/run_all.py
```

单独观察某个程序时，可指定 4 位输入和时钟数：

```powershell
python easyeda/TD4-v1.3-REPLICA/simulation/digital/td4_sim.py software/test/test_5_invert.s --input 0x5 --cycles 96
```

需要交互式单步、断点、内部控制信号和波形时，双击：

```text
easyeda/TD4-v1.3-REPLICA/simulation/debugger/启动-TD4调试器.cmd
```

调试器无需联网，详细说明见 `debugger/README.md`。

`TD4-physical.net` 是从 5 个嘉立创物理原理图页提取的正式网表。PCB 或原理图发生改变后，必须重新导出该文件、`reference/pcb-pad-map.json` 和 `manufacturing/` 内的生产资料，再运行全部验证，旧报告不能沿用。
