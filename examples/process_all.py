#!/usr/bin/env python
"""
Process all INP files in the example directory.
Parses, converts to NumPy, and exports to VTK.
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from abqparser import AbaqusParser, ExportSuite


def process_file(inp_path: str, output_dir: str):
    """Process a single INP file."""
    basename = os.path.splitext(os.path.basename(inp_path))[0]
    print(f"\n{'='*50}")
    print(f"Processing: {basename}")
    print('='*50)
    
    start = time.time()
    
    # Parse (includes NumPy conversion)
    print("Parsing...")
    parser = AbaqusParser()
    model = parser.parse(inp_path)
    
    # Count
    total_nodes = sum(
        len(n.get('coords', [])) if isinstance(n, dict) else 0 
        for n in model['nodes'].values()
    )
    total_elems = sum(
        len(e.get('nodes', [])) if isinstance(e, dict) else 0 
        for e in model['elements'].values()
    )
    print(f"  Nodes: {total_nodes:,}")
    print(f"  Elements: {total_elems:,}")
    print(f"  Materials: {len(model['materials'])}")
    
    # Export VTK
    os.makedirs(output_dir, exist_ok=True)
    vtk_path = os.path.join(output_dir, f"{basename}.vtk")
    
    print(f"Exporting to VTK...")
    exporter = ExportSuite()
    exporter.to_vtk(model, vtk_path, format='legacy')
    
    elapsed = time.time() - start
    size_kb = os.path.getsize(vtk_path) / 1024
    
    print(f"  Time: {elapsed:.2f}s")
    print(f"  VTK: {vtk_path} ({size_kb:.1f} KB)")
    
    return {
        'name': basename,
        'nodes': total_nodes,
        'elements': total_elems,
        'time': elapsed,
        'size_kb': size_kb
    }


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    example_dir = os.path.join(script_dir, '..', 'example')
    output_dir = os.path.join(script_dir, 'output')
    
    # Find all inp files
    inp_files = sorted([
        f for f in os.listdir(example_dir) 
        if f.endswith('.inp')
    ])
    
    if not inp_files:
        print("No INP files found!")
        return
    
    print(f"Found {len(inp_files)} INP files")
    
    results = []
    for inp_file in inp_files:
        inp_path = os.path.join(example_dir, inp_file)
        result = process_file(inp_path, output_dir)
        results.append(result)
    
    # Summary
    print(f"\n{'='*50}")
    print("SUMMARY")
    print('='*50)
    print(f"{'File':<20} {'Nodes':>10} {'Elems':>10} {'Time':>8} {'Size':>10}")
    print('-'*50)
    for r in results:
        print(f"{r['name']:<20} {r['nodes']:>10,} {r['elements']:>10,} {r['time']:>7.2f}s {r['size_kb']:>9.1f}KB")
    
    total_time = sum(r['time'] for r in results)
    print(f"\nTotal time: {total_time:.2f}s")
    print(f"Output: {output_dir}")


if __name__ == '__main__':
    main()
