# TD4 v1.3 生产资料

本目录是嘉立创 EDA 专业版实时 PCB 导出的生产候选资料。

- `TD4-v1.3-REPLICA-Gerber.zip`：制板文件，含双层铜、双层阻焊、双层丝印、板框及 PTH/NPTH/过孔钻孔。
- `TD4-v1.3-REPLICA-BOM.csv`：198 个元件，按 45 个物料组汇总。
- `TD4-v1.3-REPLICA-PickAndPlace.csv`：198 个顶层元件坐标，单位 mm。
- `TD4-v1.3-REPLICA-IPC-D-356A.356a`：焊盘与过孔电气测试网表。
- `TD4-v1.3-REPLICA-PCB-Info.txt`：板尺寸、层数、元件、焊盘、网络、过孔与走线统计。
- `TD4-v1.3-REPLICA-PCB-Netlist.enet`：嘉立创专业版 PCB 网表。
- `TD4-v1.3-REPLICA-COMPLETE.epro2`：完整工程备份。
- `manifest.json`：文件大小与 SHA-256。
- `verification.json`、`verification.md`：生产资料验收结果。

重新验证：

```powershell
python easyeda/TD4-v1.3-REPLICA/scripts/verify-manufacturing.py
```

当前验证状态为 PASS。下单前仍需阅读 `../复刻进度.md` 中的已知限制与首板上电要求。
