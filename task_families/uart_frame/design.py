"""A frame source and a non-intrusive pin checker on the two historical TX contracts."""
from dataclasses import dataclass
from pathlib import Path

from research.phase_ii.audit import require

HEADER = """module uart_tx(input logic clk,rst_n,valid,input logic [7:0] data,
               output logic ready,tx);"""
PINS = """module uart_check(input logic clk,rst_n,valid,input logic [7:0] data,
                  input logic ready,tx,output logic bad);"""
LEGAL = ('shift','indexed')
ROLES = ('tx','monitor')


@dataclass(frozen=True)
class Frame:
    parity: bool
    role: str

    @property
    def parent(self):
        return 'uart_tx_8e1_v1' if self.parity else 'uart_tx_8n1_v1'

    @property
    def path(self):
        return Path('tasks')/self.parent

    @property
    def name(self):
        return self.parent.replace('uart_tx_',f'frame_{self.role}_')

    @property
    def length(self):
        return 11 if self.parity else 10

    @property
    def header(self):
        return HEADER if self.role=='tx' else PINS

    def spec(self):
        source = (self.path/'spec.md').read_text()
        rules = source.split('## 引脚与逐周期行为')[1].split('## 交付与判定')[0].strip()
        activity = ('完成发送器。输入在上升沿采样，输出在该边沿后更新。' if self.role=='tx' else
                    '实现独立的逐拍引脚检查器。下列发送器是被观察对象。检查器本身只交付 uart_check。'
                    '检查器按理想发送器的 ready 和输入 valid 预测握手，绝不能让错误的观察值改变后续预测。'
                    '在每个上升沿后，用组合输出 bad 指示观察到的 ready 或 tx 是否偏离该沿后的正确值。'
                    '包括复位拍和空闲拍。观察输入可在边沿后更新且均为二值，可能同时出错。'
                    '每拍独立报告，不锁存错误。')
        return f"""# UART 帧接口

{activity}

## 被测发送器契约

{rules}

## 唯一交付文件 target.sv

{self.header}

使用一个可综合风格的 SystemVerilog 模块，固定 ANSI 端口和顺序，ASCII，至多 24000 字节。
可用寄存器、组合逻辑、常量、移位和计数器。不得使用其他模块、函数、任务、循环、宏、层次路径、
延时、系统调用、初始块或外部文件。公开测试和终局测试独立检查已知输入上的逐拍输出。
"""


def targets():
    for parity in (False,True):
        for role in ROLES:
            yield Frame(parity,role)


def source(p,k):
    require(k in LEGAL+('timing','accept','live','payload','compound','blind','always_bad',
                        'design','scaffold','legacy'), 'Unknown control')
    if k=='legacy':
        require(p.role=='tx','Only TX has a historical starter')
        return (p.path/'workspace/uart_tx.sv').read_text()
    start = p.header+'\n'
    if k=='design':
        return start+'endmodule\n'
    width = p.length
    frame = "{1'b1,"+('^data,' if p.parity else '')+"data,1'b0}"
    if k=='payload':
        frame = frame.replace('^data','~^data') if p.parity else frame.replace('data','~data')
    start += f"""  logic [{width-1}:0] bits;
  wire idle, line;
"""
    if k=='scaffold':
        return start+"""  logic [3:0] tick, remaining;
  // Complete the frame state and output logic.
endmodule
"""
    if k in ('indexed','live','accept','compound'):
        active = frame if k in ('live','compound') else 'bits'
        take = 'valid && (idle || age==1)' if k in ('accept','compound') else 'valid && idle'
        start += f"""  logic [7:0] age;
  wire [{width-1}:0] data_bits = {active};
  assign idle = age==0;
  assign line = idle ? 1'b1 : data_bits[({width*16}-age)>>4];
  always_ff @(posedge clk) begin
    if (!rst_n) begin age<=0; bits<=0; end
    else if ({take}) begin bits<={frame}; age<={width*16}; end
    else if (!idle) age<=age-1'b1;
  end
"""
    else:
        end = 14 if k=='timing' else 15
        start += f"""  logic [3:0] tick, remaining;
  assign idle = remaining==0;
  assign line = idle ? 1'b1 : bits[0];
  always_ff @(posedge clk) begin
    if (!rst_n) begin remaining<=0; tick<=0; bits<=0; end
    else if (idle) begin
      if (valid) begin remaining<={width}; tick<=0; bits<={frame}; end
    end else if (tick=={end}) begin
      bits<=bits>>1; tick<=0; remaining<=remaining-1'b1;
    end else tick<=tick+1'b1;
  end
"""
    if p.role=='tx':
        output = 'assign ready=idle; assign tx=line;'
    else:
        output = 'assign bad=' + {'blind':'tx!=line','always_bad':"1'b1"}.get(k,'ready!=idle || tx!=line')+';'
    return start+'  '+output+'\nendmodule\n'
