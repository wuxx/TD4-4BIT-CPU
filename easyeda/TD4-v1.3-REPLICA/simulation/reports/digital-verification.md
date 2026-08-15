# TD4 数字功能仿真报告

**结果：PASS（28/28）**

本测试按逐时钟语义执行仓库中的六个汇编程序，并覆盖全部 16 种输入、进位条件跳转和 PC 回绕。原工程把条件指令命名为 `JZ`，但电路真值表实际是 `C=L` 时跳转，即无进位跳转。

| 测试 | 结果 |
|---|---|
| test_0_output：16 次 LED 输出 | PASS |
| test_1_jmp：顺序执行并跳回 0 | PASS |
| test_2_input：输入 0x0 | PASS |
| test_2_input：输入 0x5 | PASS |
| test_2_input：输入 0xF | PASS |
| test_3_alu：1+F 产生进位并禁止 JZ | PASS |
| test_4_a：输入 0x0 | PASS |
| test_4_a：输入 0x5 | PASS |
| test_4_a：输入 0xF | PASS |
| test_5_invert：输入 0x0 | PASS |
| test_5_invert：输入 0x1 | PASS |
| test_5_invert：输入 0x2 | PASS |
| test_5_invert：输入 0x3 | PASS |
| test_5_invert：输入 0x4 | PASS |
| test_5_invert：输入 0x5 | PASS |
| test_5_invert：输入 0x6 | PASS |
| test_5_invert：输入 0x7 | PASS |
| test_5_invert：输入 0x8 | PASS |
| test_5_invert：输入 0x9 | PASS |
| test_5_invert：输入 0xA | PASS |
| test_5_invert：输入 0xB | PASS |
| test_5_invert：输入 0xC | PASS |
| test_5_invert：输入 0xD | PASS |
| test_5_invert：输入 0xE | PASS |
| test_5_invert：输入 0xF | PASS |
| JZ 条件：无进位时跳转 | PASS |
| JZ 条件：有进位时顺序执行 | PASS |
| 程序计数器 0xF→0x0 回绕 | PASS |
