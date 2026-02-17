"""
Example: Parse from String
从字符串解析 INP 内容
"""

from abqparser import AbaqusParser

# INP content as string
inp_content = """*Heading
Simple Beam Model
*Preprint, echo=NO, model=NO
*Node
1, 0.0, 0.0, 0.0
2, 1.0, 0.0, 0.0
3, 2.0, 0.0, 0.0
4, 0.0, 1.0, 0.0
5, 1.0, 1.0, 0.0
6, 2.0, 1.0, 0.0
*Element, type=C3D8, elset=Beam
1, 1, 2, 5, 4, 1, 2, 5, 4
2, 2, 3, 6, 5, 2, 3, 6, 5
*Material, name=Steel
*Elastic
200.E9, 0.3
*Density
7850.0
"""

# Parse from string
parser = AbaqusParser()
model = parser.parse_string(inp_content)

# Display results
print("Model parsed from string:")
print(f"  Heading: {model['metadata'].get('heading', 'N/A')}")
print(f"  Nodes: {sum(len(n.get('data', [])) for n in model['nodes'].values())}")
print(f"  Elements: {sum(len(e.get('data', [])) for e in model['elements'].values())}")
print(f"  Materials: {list(model['materials'].keys())}")
