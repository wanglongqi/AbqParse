"""
Example: Access Materials
访问材料属性
"""

import sys
import os

# Add src to path for testing
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from abqparser import AbaqusParser

# Input file
inp_file = os.path.join(os.path.dirname(__file__), '..', 'example', 'master.inp')

# Parse
parser = AbaqusParser()
model = parser.parse(inp_file)

# Access materials
print("Materials in model:")
print("=" * 50)

materials = model['materials']

for mat_name, mat_data in materials.items():
    print(f"\n{mat_name}:")
    print(f"  Parameters: {mat_data.get('params', {})}")
    
    properties = mat_data.get('properties', {})
    print(f"  Properties ({len(properties)}):")
    
    for prop_name, prop_data in properties.items():
        params = prop_data.get('params', {})
        data = prop_data.get('data', [])
        
        print(f"    {prop_name}:")
        if params:
            print(f"      Parameters: {params}")
        if data:
            print(f"      Data lines: {len(data)}")
            # Show first few lines
            for line in data[:3]:
                print(f"        {line}")
            if len(data) > 3:
                print(f"        ... ({len(data) - 3} more)")
