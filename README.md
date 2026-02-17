# AbqParser

High-Performance Abaqus INP Parser with Streaming Dispatcher Architecture

## Installation

```bash
pip install abqparser
```

Or install in development mode:

```bash
cd abqparser
pip install -e .
```

## Quick Start

```python
from abqparser import AbaqusParser, ExportSuite

# Parse an INP file (NumPy conversion built-in)
parser = AbaqusParser()
model = parser.parse("model.inp")

# Export to VTK for visualization
exporter = ExportSuite()
exporter.to_vtk(model, "mesh.vtk")
```

## Architecture

The parser uses a **Streaming Dispatcher Pattern**:

```
┌─────────────────────────────────────────────────────────────┐
│  Generator (yield_blocks) - O(1) memory, line-by-line    │
└─────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│  Dispatcher (InpEngine) - getattr routing                │
└─────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│  Handlers + Context Stack - NumPy conversion            │
└─────────────────────────────────────────────────────────────┘
```

### Key Features

- **Streaming Scanner**: Generator-based, O(1) memory complexity
- **Dispatcher Pattern**: Dynamic routing via `getattr(handle_{keyword})`
- **Context Stack**: Tracks PART/ASSEMBLY/STEP nesting
- **NumPy Integration**: Direct array conversion for Nodes/Elements

## API Reference

### AbaqusParser

```python
from abqparser import AbaqusParser, ParseOptions

# Default options
parser = AbaqusParser()

# Custom options
parser = AbaqusParser(ParseOptions(
    use_numpy=True,      # Built-in NumPy conversion
    max_workers=4,       # Thread pool for *INCLUDE
))

# Parse from file
model = parser.parse("model.inp")

# Parse from string
model = parser.parse_string(inp_content)
```

### Model Structure

The parsed model is a dictionary:

```python
model = {
    'metadata': {'heading': 'Model Name', ...},
    'nodes': {
        'PART-1_Default': {
            'ids': array([1, 2, ...]),      # Node IDs
            'coords': array([[x,y,z], ...])  # Coordinates (N x 3)
        }
    },
    'elements': {
        'PART-1_Default': {
            'ids': array([1, 2, ...]),      # Element IDs
            'nodes': array([[n1,n2,n3],...]),  # Node connectivity
            'type': 'C3D8'                 # Element type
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
    'assemblies': {'Assembly': {...}},
    'steps': {'Step-1': {...}},
    'other': {...}
}
```

### Export

```python
from abqparser import ExportSuite, ExportOptions

exporter = ExportSuite(ExportOptions(compression='gzip'))

# VTK Legacy (.vtk)
exporter.to_vtk(model, "mesh.vtk", format='legacy')

# VTK XML (.vtu)
exporter.to_vtk(model, "mesh.vtu", format='xml')

# HDF5 (requires h5py)
exporter.to_hdf5(model, "model.h5")
```

## Extending the Parser

Add support for new Abaqus keywords by implementing handler methods:

### Adding a Simple Keyword Handler

```python
from abqparser.core_parser import InpEngine

class CustomEngine(InpEngine):
    
    def handle_surface(self, params, data_lines, keyword):
        """Handle *SURFACE keyword."""
        # Parse surface data
        surface_name = params.get('NAME', 'default')
        self.model['other'].setdefault('SURFACE', {})[surface_name] = {
            'params': params,
            'data': data_lines
        }

# Use custom engine
engine = CustomEngine()
model = engine.parse('model.inp')
```

### Adding a Container Keyword (with nesting)

```python
class CustomEngine(InpEngine):
    
    def handle_interaction(self, params, data_lines, keyword):
        """Handle *INTERACTION - pushes to stack."""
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
        """Handle *END INTERACTION - pops from stack."""
        if self.stack and self.stack[-1].get('type') == 'INTERACTION':
            self.stack.pop()
    
    def handle_contact(self, params, data_lines, keyword):
        """Handle *CONTACT inside INTERACTION."""
        # Find current interaction in stack
        for item in reversed(self.stack):
            if item.get('type') == 'INTERACTION':
                item['data']['properties'][params.get('NAME', 'default')] = {
                    'params': params,
                    'data': data_lines
                }
                break
```

### Adding a Data Block with NumPy

```python
class CustomEngine(InpEngine):
    
    def handle_amplitude(self, params, data_lines, keyword):
        """Handle *AMPLITUDE data block."""
        if not data_lines:
            return
        
        import numpy as np
        
        # Parse amplitude data
        text = '\n'.join(data_lines)
        values = np.fromstring(text.replace(',', ' '), sep=' ')
        
        # Reshape: time, value pairs
        n = len(values) // 2
        values = values[:n*2].reshape(n, 2)
        
        name = params.get('NAME', 'default')
        self.model['other'].setdefault('AMPLITUDE', {})[name] = {
            'params': params,
            'time': values[:, 0],
            'value': values[:, 1]
        }
```

## Performance

| File | Nodes | Elements | Parse Time | VTK Size |
|------|-------|----------|-----------|----------|
| hex.inp | 225 | 200 | <0.01s | 8.7 KB |
| hochbauplatte.inp | 2,338 | 2,209 | 0.01s | 97 KB |
| uprofile.inp | 4,592 | 4,440 | 0.03s | 186 KB |
| master.inp | 264,265 | 273,102 | 1.9s | 19.1 MB |

## Dependencies

- Python >= 3.8
- numpy >= 1.20.0

Optional:
- h5py >= 3.0.0 (for HDF5 export)

## License

MIT
