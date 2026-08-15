"use strict";
const assert = require("node:assert/strict");
const C = require("./core.js");

function run(source, input, cycles) {
  const { program } = C.assemble(source);
  const state = C.initialState();
  const trace = [];
  for (let i = 0; i < cycles; i++) trace.push(C.step(program, state, input));
  return { state, trace };
}

assert.deepEqual(C.assemble("MOV A, 0xF\nIN B\nOUT B").program, [0x3F, 0x60, 0x90]);
assert.equal(C.disassemble(0xE2), "JZ 0x2");
assert.deepEqual(C.assemble(".BYTE 0xA5\nDB 15").program, [0xA5, 0x0F]);
assert.throws(() => C.assemble("BAD 0x1"), /无法识别/);
assert.throws(() => C.assemble(Array(17).fill("OUT 0x0").join("\n")), /只有 16 字/);

let result = run("OUT 0x1\nOUT 0x2\nOUT 0x4\nJMP 0x0", 0, 8);
assert.deepEqual(result.trace.filter(t => t.outputEvent !== null).map(t => t.outputEvent), [1, 2, 4, 1, 2, 4]);

result = run("IN B\nADD B, 0x1\nOUT B\nJMP 0x1", 5, 8);
assert.equal(result.trace[0].after.b, 5);
assert.deepEqual(result.trace.filter(t => t.outputEvent !== null).map(t => t.outputEvent), [6, 7]);

// JZ 使用旧进位：1 + 15 产生进位，因此不跳；下一条非加法清进位，之后 JZ 才跳。
result = run("MOV B, 0x1\nADD B, 0xF\nJZ 0x0\nOUT 0xA", 0, 4);
assert.equal(result.trace[1].after.carry, true);
assert.equal(result.trace[2].after.pc, 3);
assert.equal(result.trace[3].outputEvent, 0xA);

// 复核 4 位输入取反程序的全部输入。
const invert = "MOV A, 0xF\nIN B\nADD A, 0x1\nADD B, 0x1\nJZ 0x2\nMOV B, A\nOUT B\nJMP 0x7";
for (let input = 0; input < 16; input++) {
  result = run(invert, input, 96);
  const outputs = result.trace.filter(t => t.outputEvent !== null).map(t => t.outputEvent);
  assert.ok(outputs.length > 0, `输入 ${input} 没有输出`);
  assert.equal(outputs[0], 15 - input, `输入 ${input} 的取反错误`);
}

console.log("TD4 浏览器仿真核心测试通过：汇编、跳转、输入输出、进位、16 种取反输入");
