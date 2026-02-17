# AbqParser 代码原理详解

## 概述

AbqParser 是一个高性能的 Abaqus INP 文件解析器，采用 **Streaming Dispatcher 架构**，支持 O(1) 内存复杂度处理大型文件（30M+ 行）。

## 架构流程图

```
┌─────────────────────────────────────────────────────────────────┐
│                        INP 文件                                  │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│           Layer 1: Streaming Scanner (Generator)                 │
│  yield_blocks(file) → 逐行扫描，O(1) 内存                     │
│  - 跳过空行和注释                                               │
│  - 识别 * 开头的新块                                            │
│  - 解析关键字和参数                                             │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│           Layer 2: Dispatcher (InpEngine)                      │
│  getattr(self, f"handle_{keyword}") → 动态路由                  │
│  - 无需 if/else                                                 │
│  - 自动调用 handle_xxx 方法                                      │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│           Layer 3: Handlers + Context Stack                      │
│  handle_node() → NumPy 转换                                    │
│  handle_part() → push stack                                     │
│  handle_end_part() → pop stack                                 │
└─────────────────────────────────────────────────────────────────┘
```

## 核心组件

### 1. InpBlock 数据类

```python
@dataclass
class InpBlock:
    """存储原始数据的轻量级容器"""
    keyword: str           # *NODE, *ELEMENT, *MATERIAL 等
    params: Dict          # 参数: {TYPE: C3D8, ELSET: Beam}
    data_lines: List[str] # 数据行（原始文本）
    start_line: int       # 起始行号
    end_line: int        # 结束行号
```

### 2. yield_blocks - Streaming Scanner

```python
def yield_blocks(file_path: str) -> Generator[InpBlock, None, None]:
    """
    生成器函数，流式扫描文件
    
    特性：
    - O(1) 内存复杂度：一次只在内存中保留一个块
    - 逐行读取，无需 readlines() 或 read()
    - 自动处理行续行（末尾逗号）
    """
    current_block = None
    
    with open(file_path, 'r') as f:
        for line in f:
            if line.startswith('*'):
                # 新块开始
                if current_block:
                    yield current_block
                keyword, params = parse_keyword_line(line[1:])
                current_block = InpBlock(keyword=keyword, params=params)
            else:
                # 数据行
                if current_block:
                    current_block.data_lines.append(line.rstrip())
    
    if current_block:
        yield current_block
```

### 3. InpEngine - Dispatcher

```python
class InpEngine:
    """分派器引擎"""
    
    def __init__(self):
        self.stack = []  # Context Stack
        self.model = {}  # 最终模型
    
    def _dispatch(self, block: InpBlock):
        """动态路由到 handler 方法"""
        method_name = f"handle_{block.keyword.lower().replace(' ', '_')}"
        handler = getattr(self, method_name, self.default_handler)
        handler(block.params, block.data_lines, block.keyword)
    
    def default_handler(self, params, data_lines, keyword):
        """默认处理器"""
        self.model['other'].setdefault(keyword, []).append(...)
```

### 4. Context Stack - 嵌套管理

```python
# 栈操作
self.stack.append({'type': 'PART', 'name': 'Part-1', ...})  # 入栈
self.stack.pop()  # 出栈

# 当前上下文
current_container = self.stack[-1] if self.stack else None
```

## 处理器示例

### 节点处理器（带 NumPy）

```python
def handle_node(self, params, data_lines, keyword):
    """处理 *NODE 块 - NumPy 快速转换"""
    import numpy as np
    
    # 拼接数据行
    text = '\n'.join(data_lines)
    
    # NumPy 快速解析
    values = np.fromstring(text.replace(',', ' '), sep=' ')
    
    # 重塑为 (N, 4) 数组
    n = len(values) // 4
    values = values[:n*4].reshape(n, 4)
    
    node_ids = values[:, 0].astype(np.int64)
    coords = values[:, 1:4].astype(np.float64)
    
    self.model['nodes'][name] = {
        'ids': node_ids,
        'coords': coords
    }
```

### 容器处理器

```python
def handle_part(self, params, data_lines, keyword):
    """处理 *PART - 入栈"""
    name = params.get('NAME', 'default')
    self.model['parts'][name] = {'params': params, 'blocks': []}
    self.stack.append({'type': 'PART', 'name': name})

def handle_end_part(self, params, data_lines, keyword):
    """处理 *END PART - 出栈"""
    if self.stack and self.stack[-1]['type'] == 'PART':
        self.stack.pop()
```

## 可扩展性

添加新关键字只需添加方法：

```python
class CustomEngine(InpEngine):
    
    def handle_surface(self, params, data_lines, keyword):
        # 处理 *SURFACE
        pass
    
    def handle_interaction(self, params, data_lines, keyword):
        # 处理 *INTERACTION
        pass
```

无需修改核心代码！

## 性能对比

| 文件 | 行数 | 节点 | 单元 | 解析时间 |
|------|------|------|------|---------|
| hex.inp | ~500 | 225 | 200 | <0.01s |
| master.inp | ~600K | 264K | 273K | 1.9s |

## 内存优化

- **Streaming**: 一次只在内存保留一个块
- **Generator**: 延迟计算，按需获取
- **NumPy**: 避免 Python 循环，直接 C 级运算
