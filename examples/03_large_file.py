"""
Example: Large File Processing
处理大型 INP 文件 (master.inp)
"""

import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from abqparser import AbaqusParser, NumpyHandler, ExportSuite

inp_file = os.path.join(os.path.dirname(__file__), '..', 'example', 'master.inp')

print(f"Processing: {inp_file}")
print("=" * 50)

# 1. Parse (includes NumPy conversion)
print("\n1. Parsing...")
start = time.time()
parser = AbaqusParser()
model = parser.parse(inp_file)
parse_time = time.time() - start

# Count nodes/elements
total_nodes = 0
for node_data in model['nodes'].values():
    if isinstance(node_data, dict) and 'coords' in node_data:
        total_nodes += len(node_data['coords'])

total_elems = 0
for elem_data in model['elements'].values():
    if isinstance(elem_data, dict) and 'nodes' in elem_data:
        total_elems += len(elem_data['nodes'])

print(f"   Time: {parse_time:.2f}s")
print(f"   Nodes: {total_nodes:,}")
print(f"   Elements: {total_elems:,}")
print(f"   Materials: {len(model['materials'])}")

# 2. Already has NumPy data
print("\n2. NumPy conversion: done in parser")

# 3. Export
print("\n3. Exporting to VTK...")
output_file = os.path.join(os.path.dirname(__file__), 'output', 'master_large.vtk')
os.makedirs(os.path.dirname(output_file), exist_ok=True)

start = time.time()
exporter = ExportSuite()
exporter.to_vtk(model, output_file, format='legacy')
export_time = time.time() - start

print(f"   Time: {export_time:.2f}s")
print(f"   File size: {os.path.getsize(output_file) / 1024 / 1024:.1f} MB")

print("\n" + "=" * 50)
print(f"Total time: {parse_time + export_time:.2f}s")
