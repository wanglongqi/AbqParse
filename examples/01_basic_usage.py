"""
Example: Basic Usage
最简单的示例 - 解析 INP 文件并导出 VTK
"""

import os
import sys

# Add parent src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from abqparser import AbaqusParser, NumpyHandler, ExportSuite
import os

# Input file - relative to package root
inp_file = os.path.join(os.path.dirname(__file__), '..', 'example', 'hex.inp')

# 1. Parse INP file (with NumPy conversion built-in)
print("Parsing INP file...")
parser = AbaqusParser()
model = parser.parse(inp_file)

print(f"  Nodes: {len(model['nodes'])} blocks")
print(f"  Elements: {len(model['elements'])} blocks")
print(f"  Materials: {len(model['materials'])}")

# 2. Check NumPy data (already converted by parser)
print("\nNumPy data:")

for name, node_data in model['nodes'].items():
    if 'coords' in node_data:
        print(f"  Nodes '{name}': {len(node_data['coords'])} nodes")
    elif 'data' in node_data:
        handler = NumpyHandler()
        ids, coords = handler.parse_nodes('\n'.join(node_data['data']), name)
        model['nodes'][name] = {'ids': ids, 'coords': coords}
        print(f"  Nodes '{name}': {len(ids)} nodes")

for name, elem_data in model['elements'].items():
    if 'nodes' in elem_data:
        print(f"  Elements '{name}': {len(elem_data['nodes'])} elements")
    elif 'data' in elem_data:
        handler = NumpyHandler()
        ids, nodes = handler.parse_elements(
            '\n'.join(elem_data['data']), 
            name, 
            elem_data.get('type', 'UNKNOWN')
        )
        model['elements'][name] = {
            'ids': ids, 
            'nodes': nodes, 
            'type': elem_data.get('type')
        }
        print(f"  Elements '{name}': {len(ids)} elements")

# 3. Export to VTK
print("\nExporting to VTK...")
output_file = os.path.join(os.path.dirname(__file__), 'output', 'hex_example.vtk')
os.makedirs(os.path.dirname(output_file), exist_ok=True)

exporter = ExportSuite()
exporter.to_vtk(model, output_file, format='legacy')

print(f"  Saved to: {output_file}")
print("\nDone!")
