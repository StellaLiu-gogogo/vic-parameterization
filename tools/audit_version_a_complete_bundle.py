#!/usr/bin/env python3
"""Audit Version A complete bundle lineage and exact variable inheritance."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np

from assemble_version_a_16class_bundle import VEGETATION


def equal(a, b) -> bool:
    left=np.ma.asarray(a); right=np.ma.asarray(b)
    if left.shape!=right.shape or not np.array_equal(np.ma.getmaskarray(left),np.ma.getmaskarray(right)): return False
    if np.issubdtype(left.dtype,np.floating): return bool(np.array_equal(left.filled(np.nan),right.filled(np.nan),equal_nan=True))
    return bool(np.array_equal(left.filled(0),right.filled(0)))


def compare_variable(expected, actual, lat_chunk=120) -> bool:
    if expected.dimensions!=actual.dimensions or expected.shape!=actual.shape: return False
    if expected.ndim==0: return equal(expected.getValue(),actual.getValue())
    if expected.dimensions[0]=="lat":
        return all(equal(expected[start:start+lat_chunk],actual[start:start+lat_chunk]) for start in range(0,expected.shape[0],lat_chunk))
    return all(equal(expected[index],actual[index]) for index in range(expected.shape[0]))


def compare_attributes(expected, actual) -> bool:
    if set(expected.ncattrs()) != set(actual.ncattrs()):
        return False
    for name in expected.ncattrs():
        left, right = expected.getncattr(name), actual.getncattr(name)
        left_array, right_array = np.asarray(left), np.asarray(right)
        if np.issubdtype(left_array.dtype, np.floating):
            matches = np.array_equal(left_array, right_array, equal_nan=True)
        else:
            matches = np.array_equal(left_array, right_array)
        if not matches:
            return False
    return True


def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--bundle",type=Path,required=True); parser.add_argument("--mother",type=Path,required=True); parser.add_argument("--vegetation",type=Path,required=True); parser.add_argument("--report",type=Path,required=True); args=parser.parse_args()
    if args.report.exists(): raise FileExistsError("refusing to overwrite B6 audit")
    mismatches=[]; attribute_mismatches=[]; checks={}
    with netCDF4.Dataset(args.bundle) as bundle, netCDF4.Dataset(args.mother) as mother, netCDF4.Dataset(args.vegetation) as vegetation:
        checks["variable_count_75"]=len(bundle.variables)==len(mother.variables)==75
        checks["dimensions"]={name:len(dim) for name,dim in bundle.dimensions.items()}=={name:(16 if name=="veg_class" else len(dim)) for name,dim in mother.dimensions.items()}
        checks["class_axis"]=bool(np.array_equal(bundle["veg_class"][:],np.arange(1,17)))
        for name in mother.variables:
            expected=vegetation[name] if name in VEGETATION else mother[name]
            if not compare_variable(expected,bundle[name]): mismatches.append(name)
            if not compare_attributes(expected,bundle[name]): attribute_mismatches.append(name)
        checks["exact_variable_lineage"]=not mismatches
        checks["exact_variable_attributes"]=not attribute_mismatches
    failed=[name for name,value in checks.items() if not value]
    payload={"schema_version":1,"status":"pass" if not failed else "fail","checks":checks,"failed_checks":failed,"mismatched_variables":mismatches,"attribute_mismatched_variables":attribute_mismatches,"bundle":str(args.bundle.resolve()),"mother":str(args.mother.resolve()),"vegetation":str(args.vegetation.resolve())}
    args.report.parent.mkdir(parents=True,exist_ok=True); args.report.write_text(json.dumps(payload,indent=2)+"\n")
    if failed: raise RuntimeError(f"B6 bundle audit failed: {failed}, mismatches={mismatches}")
    return 0


if __name__=="__main__": raise SystemExit(main())
