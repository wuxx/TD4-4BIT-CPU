(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.TD4Core = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const SIMPLE_OPCODES = new Map([
    ["MOV A, B", 0x10], ["IN A", 0x20], ["MOV B, A", 0x40],
    ["IN B", 0x60], ["OUT B", 0x90]
  ]);
  const IMMEDIATE_OPCODES = new Map([
    ["ADD A", 0x00], ["MOV A", 0x30], ["ADD B", 0x50],
    ["MOV B", 0x70], ["OUT", 0xB0], ["JZ", 0xE0], ["JMP", 0xF0]
  ]);

  const nibble = value => value & 0xF;
  const hex = (value, width = 1) => `0x${value.toString(16).toUpperCase().padStart(width, "0")}`;
  const bits = (value, width = 4) => value.toString(2).padStart(width, "0");

  function assembleLine(line) {
    let source = line.replace(/#.*/, "").trim().toUpperCase();
    if (!source) return null;
    source = source.replace(/\s+/g, " ").replace(/\s*,\s*/g, ", ");
    const raw = source.match(/^(?:\.BYTE|DB) (0X[0-9A-F]{1,2}|[0-9]+)$/);
    if (raw) {
      const value = Number(raw[1]);
      if (!Number.isInteger(value) || value < 0 || value > 255) throw new Error(`字节必须在 0x00～0xFF：${line.trim()}`);
      return value;
    }
    if (SIMPLE_OPCODES.has(source)) return SIMPLE_OPCODES.get(source);
    const match = source.match(/^(ADD A|MOV A|ADD B|MOV B|OUT|JZ|JMP),? (0X[0-9A-F]|[0-9]+)$/);
    if (!match) throw new Error(`无法识别指令：${line.trim()}`);
    const immediate = Number(match[2]);
    if (!Number.isInteger(immediate) || immediate < 0 || immediate > 15) {
      throw new Error(`立即数必须在 0x0～0xF：${line.trim()}`);
    }
    return IMMEDIATE_OPCODES.get(match[1]) | immediate;
  }

  function assemble(source) {
    const program = [];
    const sourceLines = [];
    const errors = [];
    source.split(/\r?\n/).forEach((line, index) => {
      try {
        const encoded = assembleLine(line);
        if (encoded !== null) {
          program.push(encoded);
          sourceLines.push(index + 1);
        }
      } catch (error) {
        errors.push(`第 ${index + 1} 行：${error.message}`);
      }
    });
    if (program.length > 16) errors.push(`TD4 ROM 只有 16 字，当前有 ${program.length} 条指令`);
    if (errors.length) throw new Error(errors.join("\n"));
    return { program, sourceLines };
  }

  function disassemble(instruction) {
    const opcode = instruction >> 4;
    const immediate = instruction & 0xF;
    const names = {
      0x0: `ADD A, ${hex(immediate)}`, 0x1: "MOV A, B", 0x2: "IN A",
      0x3: `MOV A, ${hex(immediate)}`, 0x4: "MOV B, A",
      0x5: `ADD B, ${hex(immediate)}`, 0x6: "IN B",
      0x7: `MOV B, ${hex(immediate)}`, 0x9: "OUT B",
      0xB: `OUT ${hex(immediate)}`, 0xE: `JZ ${hex(immediate)}`,
      0xF: `JMP ${hex(immediate)}`
    };
    if (!(opcode in names)) throw new Error(`未定义操作码：${hex(instruction, 2)}`);
    return names[opcode];
  }

  function initialState() {
    return { a: 0, b: 0, out: 0, pc: 0, carry: false, cycle: 0 };
  }

  function cloneState(state) {
    return { a: state.a, b: state.b, out: state.out, pc: state.pc,
      carry: Boolean(state.carry), cycle: state.cycle };
  }

  function decodeSignals(instruction, state, inputValue) {
    const opcode = instruction >> 4;
    const immediate = instruction & 0xF;
    let sourceName = "A";
    let sourceValue = state.a;
    let aluMode = "传送";
    let aluResult = sourceValue;
    let loadA = false, loadB = false, loadOut = false, loadPc = false;

    if (opcode === 0x0) { sourceName = "A"; sourceValue = state.a; aluMode = "加法"; aluResult = sourceValue + immediate; loadA = true; }
    else if (opcode === 0x1) { sourceName = "B"; sourceValue = state.b; aluResult = sourceValue; loadA = true; }
    else if (opcode === 0x2) { sourceName = "INPUT"; sourceValue = inputValue; aluResult = sourceValue; loadA = true; }
    else if (opcode === 0x3) { sourceName = "ZERO"; sourceValue = 0; aluResult = immediate; loadA = true; }
    else if (opcode === 0x4) { sourceName = "A"; sourceValue = state.a; aluResult = sourceValue; loadB = true; }
    else if (opcode === 0x5) { sourceName = "B"; sourceValue = state.b; aluMode = "加法"; aluResult = sourceValue + immediate; loadB = true; }
    else if (opcode === 0x6) { sourceName = "INPUT"; sourceValue = inputValue; aluResult = sourceValue; loadB = true; }
    else if (opcode === 0x7) { sourceName = "ZERO"; sourceValue = 0; aluResult = immediate; loadB = true; }
    else if (opcode === 0x9) { sourceName = "B"; sourceValue = state.b; aluResult = sourceValue; loadOut = true; }
    else if (opcode === 0xB) { sourceName = "ZERO"; sourceValue = 0; aluResult = immediate; loadOut = true; }
    else if (opcode === 0xE) { sourceName = "ZERO"; sourceValue = 0; aluResult = immediate; loadPc = !state.carry; }
    else if (opcode === 0xF) { sourceName = "ZERO"; sourceValue = 0; aluResult = immediate; loadPc = true; }

    return {
      opcode, immediate, sourceName, sourceValue: nibble(sourceValue), aluMode,
      aluResult: nibble(aluResult), aluCarry: aluResult > 0xF,
      loadA, loadB, loadOut, loadPc,
      loadAN: loadA ? 0 : 1, loadBN: loadB ? 0 : 1,
      loadOutN: loadOut ? 0 : 1, loadPcN: loadPc ? 0 : 1
    };
  }

  function step(program, state, inputValue) {
    inputValue = Number(inputValue);
    if (!Number.isInteger(inputValue) || inputValue < 0 || inputValue > 15) {
      throw new Error("输入必须在 0x0～0xF 之间");
    }
    if (state.pc >= program.length) throw new Error(`PC=${hex(state.pc)} 指向未编程的 ROM 地址`);
    const instruction = program[state.pc];
    const opcode = instruction >> 4;
    const immediate = instruction & 0xF;
    const before = cloneState(state);
    const signals = decodeSignals(instruction, before, inputValue);
    const oldCarry = state.carry;
    let nextPc = nibble(state.pc + 1);
    let nextCarry = false;
    let outputEvent = null;

    if (opcode === 0x0) { const result = state.a + immediate; state.a = nibble(result); nextCarry = result > 0xF; }
    else if (opcode === 0x1) state.a = state.b;
    else if (opcode === 0x2) state.a = inputValue;
    else if (opcode === 0x3) state.a = immediate;
    else if (opcode === 0x4) state.b = state.a;
    else if (opcode === 0x5) { const result = state.b + immediate; state.b = nibble(result); nextCarry = result > 0xF; }
    else if (opcode === 0x6) state.b = inputValue;
    else if (opcode === 0x7) state.b = immediate;
    else if (opcode === 0x9) { state.out = state.b; outputEvent = state.out; }
    else if (opcode === 0xB) { state.out = immediate; outputEvent = state.out; }
    else if (opcode === 0xE) { if (!oldCarry) nextPc = immediate; }
    else if (opcode === 0xF) nextPc = immediate;
    else throw new Error(`未定义操作码：${hex(instruction, 2)}`);

    state.pc = nextPc;
    state.carry = nextCarry;
    state.cycle += 1;
    return {
      cycle: before.cycle, pc: before.pc, instruction,
      mnemonic: disassemble(instruction), input: inputValue,
      before, after: cloneState(state), signals, outputEvent
    };
  }

  return { SIMPLE_OPCODES, IMMEDIATE_OPCODES, nibble, hex, bits, assembleLine,
    assemble, disassemble, initialState, cloneState, decodeSignals, step };
});
