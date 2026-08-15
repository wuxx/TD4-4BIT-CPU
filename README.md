![TD4](https://github.com/wuxx/TD4-4BIT-CPU/blob/master/doc/TD4.jpg)

## TD4 实板级 HTML 模拟器

本仓库包含一个无需联网的浏览器模拟器，其界面、器件位置和引脚均与 TD4 v1.3 复刻电路板对应。它不是只有寄存器数值的抽象模拟器：可以直接点击板上的 INPUT 和 ROM 拨码开关，并观察每个芯片引脚、焊盘及整条网络的高低电平。

- [打开模拟器目录](easyeda/TD4-v1.3-REPLICA/simulation/debugger/)
- [查看完整使用说明](easyeda/TD4-v1.3-REPLICA/simulation/debugger/README.md)
- [查看复刻工程、仿真和验证说明](easyeda/TD4-v1.3-REPLICA/simulation/README.md)

Windows 用户克隆或下载仓库后，双击下面的文件即可启动：

```text
easyeda/TD4-v1.3-REPLICA/simulation/debugger/启动-TD4调试器.cmd
```

也可以直接用浏览器打开 `easyeda/TD4-v1.3-REPLICA/simulation/debugger/index.html`。模拟器支持汇编、复位、手动/连续时钟、PC 断点、网络追踪、实时控制信号、执行记录导出和 VCD 波形导出。板面默认完整适应窗口且不产生板内滚动条，仍可缩放和拖动查看细节。

模拟器的数据由嘉立创 EDA 物理设计生成并经过自动校验：共映射 **198 个器件、825 个引脚、222 个网络和 16×8 位 ROM**。它用于理解和调试数字逻辑；电源完整性、真实边沿和 RC 时序仍应在首板上使用万用表、逻辑分析仪或示波器验证。

#### [自己动手做CPU 之 TD4 前言](https://www.bilibili.com/video/av19607028/) ####
#### [自己动手做CPU 之 TD4 原理分析0-系统综述](https://www.bilibili.com/video/av19608406/) ####
#### [自己动手做CPU 之 TD4 原理分析1-[时钟、复位]](https://www.bilibili.com/video/av19609356/) ####
#### [自己动手做CPU 之 TD4 原理分析2-[存储器、输入、输出]](https://www.bilibili.com/video/av19637295/) ####
#### [自己动手做CPU 之 TD4 原理分析3-[控制器、运算器]](https://www.bilibili.com/video/av19640430/) ####
\#LOAD0 = D6 | D7  
\#LOAD1 = #D6 | D7  
\#LOAD2 = #(#D6 & D7)  
\#LOAD3 = #(D6 & D7 & (#C | D4))  
SEL_A   = D4 | D7  
SEL_B   = D5


#### [自己动手做CPU 之 TD4 PCB及元器件](https://www.bilibili.com/video/av20360412/) ####
#### [自己动手做CPU 之 TD4 焊接测试0-说明](https://www.bilibili.com/video/av20396047/) ####
A.  先焊接尺寸小，低的元器件，再焊接高的元器件，推荐焊接顺序如下:  
    1. 发光LED，二极管1N4148，直插电阻，USB接口。  
    2. IC插座  
    3. 8位拨码开关、4位拨码开关  
    4. 按键开关，电解电容，拨动开关  

B.  注意芯片插座，8位拨码开关和4位拨码开关的焊接方向  
#### [自己动手做CPU 之 TD4 焊接测试1-[焊接]](https://www.bilibili.com/video/av20396487/) ####
#### [自己动手做CPU 之 TD4 焊接测试2-[测试]](https://www.bilibili.com/video/av20400512/) ####

#### [自己动手做CPU 之 TD4 后记](https://www.bilibili.com/video/av20401635/) ####
架构  
1. RAM  
2. 4bit -> 8bit  
3. ALU  
4. 中断  

指令  
1. 算术逻辑指令  
2. 寻址方式（立即数寻址、相对寻址、寄存器寻址等）  
3. call push pop  

reference0:  
[指令格式](https://github.com/wuxx/TD4-4BIT-CPU/blob/master/doc/instruction.md)  
[TD4套件](https://item.taobao.com/item.htm?spm=a1z10.1-c-s.w4004-21291591846.20.3ee420f8z442NM&id=586081308296)

reference1:  
https://hackaday.io/project/8442-ttl-based-4-bit-cpu  
https://hackaday.io/project/26215-td4-cpu  
http://kamakurium.com/wp-content/uploads/2016/01/cpu_td4  
http://visual6502.org/  
http://www.4004.com/  
