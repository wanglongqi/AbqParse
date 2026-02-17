"""
High-performance NumPy handler for Abaqus INP data blocks.
Provides fast conversion of numerical data using NumPy.
"""

import re
from typing import Dict, List, Optional, Tuple, Union
import warnings

import numpy as np


DTYPE_MAP = {
    'NODE': {'ids': np.int64, 'coords': np.float64},  # type: ignore
    'ELEMENT': {'ids': np.int64, 'nodes': np.int64},  # type: ignore
    'CLOAD': np.float64,  # type: ignore
    'DLOAD': np.float64,  # type: ignore
    'BOUNDARY': np.float64,  # type: ignore
    'DISPLACEMENT': np.float64,  # type: ignore
}


def parse_data_block(text: str, dtype_ids: np.dtype = np.int64, 
                     dtype_data: np.dtype = np.float64) -> np.ndarray:
    """
    Fast parsing of data block text to NumPy array.
    
    Args:
        text: Raw text data from data block
        dtype_ids: Data type for IDs
        dtype_data: Data type for data values
        
    Returns:
        NumPy array of shape (n, m)
    """
    if not text or not text.strip():
        return np.array([], dtype=dtype_data)
    
    lines = []
    for line in text.strip().split('\n'):
        line = line.strip()
        if line:
            parts = line.split(',')
            row = []
            for part in parts:
                part = part.strip()
                if part:
                    try:
                        if '.' in part or 'e' in part.lower():
                            row.append(float(part))
                        else:
                            row.append(int(part))
                    except ValueError:
                        row.append(np.nan)
            if row:
                lines.append(row)
    
    if not lines:
        return np.array([], dtype=dtype_data)
    
    max_cols = max(len(row) for row in lines)
    for i in range(len(lines)):
        if len(lines[i]) < max_cols:
            lines[i].extend([np.nan] * (max_cols - len(lines[i])))
    
    arr = np.array(lines, dtype=np.float64)
    return arr


def parse_nodes(text: str) -> Tuple[np.ndarray, np.ndarray]:
    """
    Parse *NODE block data efficiently.
    
    Returns:
        Tuple of (node_ids, coordinates) where coordinates is (N, 3) array
    """
    arr = parse_data_block(text)
    
    if arr.size == 0:
        return np.array([], dtype=np.int64), np.array([], dtype=np.float64).reshape(0, 3)
    
    node_ids = arr[:, 0].astype(np.int64)
    coords = arr[:, 1:4] if arr.shape[1] >= 4 else np.hstack([arr[:, 1:], np.zeros((arr.shape[0], 3 - arr.shape[1] + 1))])
    
    return node_ids, coords


def parse_elements(text: str) -> Tuple[np.ndarray, np.ndarray]:
    """
    Parse *ELEMENT block data efficiently.
    
    Returns:
        Tuple of (element_ids, node_connectivity) where node_connectivity is (N, max_nodes) array
    """
    arr = parse_data_block(text)
    
    if arr.size == 0:
        return np.array([], dtype=np.int64), np.array([], dtype=np.int64)
    
    element_ids = arr[:, 0].astype(np.int64)
    node_ids = arr[:, 1:].astype(np.int64)
    
    return element_ids, node_ids


def parse_npy_string(text: str) -> np.ndarray:
    """
    Ultra-fast parsing using np.fromstring.
    Best for large homogeneous data blocks.
    """
    if not text or not text.strip():
        return np.array([])
    
    cleaned = re.sub(r'[,\s]+', ' ', text.strip())
    cleaned = cleaned.replace('nan', '').strip()
    
    if not cleaned:
        return np.array([])
    
    try:
        arr = np.fromstring(cleaned, sep=' ')
        return arr
    except ValueError:
        return parse_data_block(text)


class NumpyHandler:
    """
    Handler for converting heavy data blocks to NumPy arrays.
    Optimized for large-scale HPC environments.
    """
    
    def __init__(self, memory_efficient: bool = False):
        self.memory_efficient = memory_efficient
        self._node_cache: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
        self._element_cache: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
    
    def parse_nodes(self, text: str, name: str = 'default') -> Tuple[np.ndarray, np.ndarray]:
        """Parse NODE block with caching."""
        if name in self._node_cache and not self.memory_efficient:
            return self._node_cache[name]
        
        ids, coords = parse_nodes(text)
        
        if not self.memory_efficient:
            self._node_cache[name] = (ids, coords)
        
        return ids, coords
    
    def parse_elements(self, text: str, name: str = 'default',
                       element_type: Optional[str] = None) -> Tuple[np.ndarray, np.ndarray]:
        """Parse ELEMENT block with caching."""
        if name in self._element_cache and not self.memory_efficient:
            return self._element_cache[name]
        
        ids, nodes = parse_elements(text)
        
        if element_type:
            ids, nodes = self._apply_element_type(ids, nodes, element_type)
        
        if not self.memory_efficient:
            self._element_cache[name] = (ids, nodes)
        
        return ids, nodes
    
    def _apply_element_type(self, element_ids: np.ndarray, 
                            node_ids: np.ndarray, 
                            element_type: str) -> Tuple[np.ndarray, np.ndarray]:
        """Apply element type-specific processing."""
        element_type = element_type.upper()
        
        num_nodes_map = {
            'S3': 3, 'S4': 4, 'S4R': 4, 'S4R5': 4,
            'S6': 6, 'S8R': 8, 'S8R5': 8,
            'C3D4': 4, 'C3D8': 8, 'C3D8R': 8, 'C3D20': 20, 'C3D20R': 20,
            'C3D10': 10, 'C3D15': 15,
            'T3D2': 2, 'T3D3': 3,
        }
        
        expected_nodes = num_nodes_map.get(element_type)
        if expected_nodes and node_ids.shape[1] > expected_nodes:
            node_ids = node_ids[:, :expected_nodes]
        
        return element_ids, node_ids
    
    def build_node_map(self, node_ids: np.ndarray, 
                       coords: np.ndarray) -> Dict[int, np.ndarray]:
        """Build a node ID to coordinates mapping."""
        return {int(nid): coord for nid, coord in zip(node_ids, coords)}
    
    def build_element_map(self, element_ids: np.ndarray,
                          node_ids: np.ndarray) -> Dict[int, np.ndarray]:
        """Build a element ID to node list mapping."""
        return {int(eid): nodes for eid, nodes in zip(element_ids, node_ids)}
    
    def merge_nodes(self, node_dicts: List[Dict[int, np.ndarray]]) -> Tuple[np.ndarray, np.ndarray]:
        """Merge multiple node dictionaries."""
        all_ids = []
        all_coords = []
        
        for node_map in node_dicts:
            for nid, coord in node_map.items():
                all_ids.append(nid)
                all_coords.append(coord)
        
        if not all_ids:
            return np.array([], dtype=np.int64), np.array([], dtype=np.float64).reshape(0, 3)
        
        all_ids = np.array(all_ids, dtype=np.int64)
        all_coords = np.array(all_coords, dtype=np.float64)
        
        sort_idx = np.argsort(all_ids)
        return all_ids[sort_idx], all_coords[sort_idx]
    
    def get_centroids(self, node_coords: np.ndarray, 
                      element_nodes: np.ndarray) -> np.ndarray:
        """Calculate element centroids."""
        if node_coords.shape[0] == 0 or element_nodes.shape[0] == 0:
            return np.array([], dtype=np.float64).reshape(0, 3)
        
        valid_nodes = element_nodes[element_nodes > 0]
        if valid_nodes.size == 0:
            return np.array([], dtype=np.float64).reshape(0, 3)
        
        centroids = np.zeros((element_nodes.shape[0], 3))
        for i, elem_nodes in enumerate(element_nodes):
            valid = elem_nodes[elem_nodes > 0]
            if len(valid) > 0:
                centroids[i] = np.mean(node_coords[valid - 1], axis=0)
        
        return centroids
    
    def clear_cache(self):
        """Clear cached data."""
        self._node_cache.clear()
        self._element_cache.clear()
    
    def get_memory_usage(self) -> int:
        """Estimate memory usage in bytes."""
        total = 0
        for ids, coords in self._node_cache.values():
            total += ids.nbytes + coords.nbytes
        for ids, nodes in self._element_cache.values():
            total += ids.nbytes + nodes.nbytes
        return total


def chunk_read(file_path: str, chunk_size: int = 1024 * 1024) -> str:
    """
    Memory-efficient chunk reader for very large files.
    
    Args:
        file_path: Path to file
        chunk_size: Size of each chunk in bytes
        
    Returns:
        Full file content as string
    """
    chunks = []
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            chunks.append(chunk)
    
    return ''.join(chunks)


def stream_data_blocks(file_path: str):
    """
    Generator that yields data blocks one at a time.
    Useful for extremely large files.
    
    Yields:
        Tuple of (keyword, parameters, data_lines)
    """
    current_block = None
    current_params = {}
    current_data = []
    
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip()
            
            if not line:
                continue
            
            if line.upper().startswith('*'):
                if current_block:
                    yield current_block, current_params, '\n'.join(current_data)
                
                if line.upper().startswith('*END'):
                    current_block = None
                    current_params = {}
                    current_data = []
                    continue
                
                parts = line[1:].split(',')
                current_block = parts[0].strip()
                current_params = {}
                
                for param in parts[1:]:
                    param = param.strip()
                    if '=' in param:
                        key, val = param.split('=', 1)
                        current_params[key.strip().upper()] = val.strip()
                
                current_data = []
            else:
                if current_block:
                    current_data.append(line)
        
        if current_block:
            yield current_block, current_params, '\n'.join(current_data)
