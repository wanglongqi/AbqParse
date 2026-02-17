# AbqParser 文档

## 简介

AbqParser 是一个高性能的 Abaqus INP 文件解析器，采用 **Streaming Dispatcher 架构**：

- **Streaming Scanner**: 基于生成器，O(1) 内存复杂度
- **Dispatcher**: 使用 `getattr` 动态路由
- **Context Stack**: 跟踪 PART/ASSEMBLY/STEP 嵌套关系
- **NumPy 集成**: 直接转换节点/单元数据

## 安装

```bash
pip install abqparser
```

或安装开发版本:

```bash
cd abqparser
pip install -e .
```

## 快速开始

```python
from abqparser import AbaqusParser, ExportSuite

# 解析 INP 文件（内置 NumPy 转换）
parser = AbaqusParser()
model = parser.parse("model.inp")

# 导出为 VTK
exporter = ExportSuite()
exporter.to_vtk(model, "mesh.vtk")
```

## 架构

```
┌─────────────────────────────────────────────────────────────┐
│  Generator (yield_blocks) - O(1) 内存，逐行扫描          │
└─────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│  Dispatcher (InpEngine) - getattr 动态路由                │
└─────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│  Handlers + Context Stack - NumPy 转换                   │
└─────────────────────────────────────────────────────────────┘
```

## API 参考

### AbaqusParser

```python
from abqparser import AbaqusParser, ParseOptions

# 默认选项
parser = AbaqusParser()

# 自定义选项
parser = AbaqusParser(ParseOptions(
    use_numpy=True,      # 内置 NumPy 转换
    max_workers=4,       # *INCLUDE 线程池
))

# 从文件解析
model = parser.parse("model.inp")

# 从字符串解析
model = parser.parse_string(inp_content)
```

### 模型结构

解析结果是一个字典：

```python
model = {
    'metadata': {'heading': '模型名称'},
    'nodes': {
        'Part-1_Default': {
            'ids': array([1, 2, ...]),        # 节点 ID
            'coords': array([[x,y,z], ...])     # 坐标 (N x 3)
        }
    },
    'elements': {
        'Part-1_Default': {
            'ids': array([1, 2, ...]),         # 单元 ID
            'nodes': array([[n1,n2,n3],...])  # 节点连接
            'type': 'C3D8'                    # 单元类型
        }
    },
    'materials': {
        'Steel': {
            'properties': {
                'ELASTIC': {'data': [[200e9, 0.3], ...]},
                'DENSITY': {'data': [[7850.0]]}
            }
        }
    },
    'parts': {'Part-1': {...}},
    'assemblies': {'Assembly': {'instances': {...}}},
    'steps': {'Step-1': {...}},
    'other': {...}
}
```

### ExportSuite

```python
from abqparser import ExportSuite, ExportOptions

exporter = ExportSuite(ExportOptions(compression='gzip'))

# VTK Legacy (.vtk)
exporter.to_vtk(model, "mesh.vtk", format='legacy')

# VTK XML (.vtu)
exporter.to_vtk(model, "mesh.vtu", format='xml')

# HDF5 (需要 h5py)
exporter.to_hdf5(model, "model.h5")
```

## 扩展解析器

通过添加 handler 方法来支持新的 Abaqus 关键字：

### 添加简单关键字

```python
from abqparser.core_parser import InpEngine

class CustomEngine(InpEngine):
    
    def handle_surface(self, params, data_lines, keyword):
        """处理 *SURFACE 关键字"""
        surface_name = params.get('NAME', 'default')
        self.model['other'].setdefault('SURFACE', {})[surface_name] = {
            'params': params,
            'data': data_lines
        }

# 使用自定义引擎
engine = CustomEngine()
model = engine.parse('model.inp')
```

### 添加容器关键字（带嵌套）

```python
class CustomEngine(InpEngine):
    
    def handle_interaction(self, params, data_lines, keyword):
        """处理 *INTERACTION - 入栈"""
        name = params.get('NAME', 'default')
        self.model['other'].setdefault('INTERACTIONS', {})[name] = {
            'params': params,
            'properties': {}
        }
        self.stack.append({
            'type': 'INTERACTION',
            'name': name,
            'data': self.model['other']['INTERACTIONS'][name]
        })
    
    def handle_end_interaction(self, params, data_lines, keyword):
        """处理 *END INTERACTION - 出栈"""
        if self.stack and self.stack[-1].get('type') == 'INTERACTION':
            self.stack.pop()
    
    def handle_contact(self, params, data_lines, keyword):
        """处理 *CONTACT（在 INTERACTION 内）"""
        for item in reversed(self.stack):
            if item.get('type') == 'INTERACTION':
                item['data']['properties'][params.get('NAME', 'default')] = {
                    'params': params,
                    'data': data_lines
                }
                break
```

### 添加数据块（带 NumPy）

```python
class CustomEngine(InpEngine):
    
    def handle_amplitude(self, params, data_lines, keyword):
        """处理 *AMPLITUDE 数据块"""
        if not data_lines:
            return
        
        import numpy as np
        
        # 解析振幅数据
        text = '\n'.join(data_lines)
        values = np.fromstring(text.replace(',', ' '), sep=' ')
        
        # 重塑: time, value 对
        n = len(values) // 2
        values = values[:n*2].reshape(n, 2)
        
        name = params.get('NAME', 'default')
        self.model['other'].setdefault('AMPLITUDE', {})[name] = {
            'params': params,
            'time': values[:, 0],
            'value': values[:, 1]
        }
```

## 性能

| 文件 | 节点 | 单元 | 解析时间 | VTK大小 |
|------|------|------|---------|---------|
| hex.inp | 225 | 200 | <0.01s | 8.7 KB |
| hochbauplatte.inp | 2,338 | 2,209 | 0.01s | 97 KB |
| uprofile.inp | 4,592 | 4,440 | 0.03s | 186 KB |
| master.inp | 264,265 | 273,102 | 1.9s | 19.1 MB |

## 依赖

- Python >= 3.8
- numpy >= 1.20.0

可选:
- h5py >= 3.0.0 (用于 HDF5 导出)

## 许可证

MIT
