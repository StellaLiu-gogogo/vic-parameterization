#!/usr/bin/env python3
"""Generate detailed global, regional, class, month, and provenance acceptance maps."""

from __future__ import annotations
import argparse, json
from pathlib import Path
import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import netCDF4
import numpy as np

CLASSES=("evergreen-needleleaf-forest","evergreen-broadleaf-forest","deciduous-needleleaf-forest",
"deciduous-broadleaf-forest","mixed-forest","closed-shrubland","open-shrubland","woody-savanna",
"savanna","grassland","permanent-wetland","cropland-including-crop-natural-mosaic",
"urban-built-up","barren")
RANGES={"lai":(0,7,"viridis"),"ndvi":(-0.2,1,"RdYlGn"),"fcanopy":(0,1,"YlGn")}
REGIONS={"amazon":(-82,-45,-20,10),"sahel":(-20,40,8,22),"europe":(-12,35,35,72),"east-asia":(95,150,15,55)}
MONTHS=("jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec")

def read(v,key): return np.asarray(np.ma.filled(v[key],np.nan),dtype="f4")

def decorate(ax,extent=None):
    ax.coastlines(resolution="110m",linewidth=.35)
    if extent: ax.set_extent(extent,crs=ccrs.PlateCarree())
    else: ax.set_global()

def save(fig,path,inventory):
    path.parent.mkdir(parents=True,exist_ok=True); fig.savefig(path,dpi=170,bbox_inches="tight")
    plt.close(fig); inventory.append(str(path.resolve()))

def panels(data,lat,lon,titles,suptitle,path,inventory,nrow,ncol,vmin,vmax,cmap,extent=None):
    projection=ccrs.PlateCarree() if extent else ccrs.Robinson()
    fig,axes=plt.subplots(nrow,ncol,figsize=(4*ncol,3*nrow),subplot_kw={"projection":projection},constrained_layout=True)
    mesh=None
    for ax,z,title in zip(np.asarray(axes).flat,data,titles):
        mesh=ax.pcolormesh(lon,lat,np.ma.masked_invalid(z),transform=ccrs.PlateCarree(),shading="auto",cmap=cmap,vmin=vmin,vmax=vmax,rasterized=True)
        decorate(ax,extent); ax.set_title(title,fontsize=9)
    for ax in np.asarray(axes).flat[len(data):]: ax.set_visible(False)
    fig.colorbar(mesh,ax=np.asarray(axes).ravel().tolist(),shrink=.65,label=suptitle.split(" | ")[0])
    fig.suptitle(suptitle,fontsize=12); save(fig,path,inventory)

def main():
    p=argparse.ArgumentParser(); p.add_argument("--product",choices=RANGES,required=True)
    p.add_argument("--dynamic",type=Path,required=True); p.add_argument("--static",type=Path,required=True)
    p.add_argument("--static-cv",type=Path,required=True); p.add_argument("--figure-root",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True); p.add_argument("--stride",type=int,default=4); a=p.parse_args()
    if a.report.exists(): raise FileExistsError(a.report)
    root=a.figure_root/a.product; inventory=[]; vmin,vmax,cmap=RANGES[a.product]; s=a.stride
    with netCDF4.Dataset(a.static) as ds, netCDF4.Dataset(a.static_cv) as cvds:
        lat=read(ds["lat"],slice(None,None,s)); lon=read(ds["lon"],slice(None,None,s))
        static=read(ds[a.product],(slice(None),slice(None),slice(None,None,s),slice(None,None,s)))
        cv=read(cvds["Cv"],(slice(None),slice(None,None,s),slice(None,None,s)))
        cv=np.where(np.isfinite(cv)&(cv>0),cv,0)
        base=f"{a.product}_static-climatology_2003-2022_strict-first-usable-fallback_cv-gt-0p001"
        # Every vegetation class, all twelve calendar months.
        for k,name in enumerate(CLASSES):
            panels(static[:,k],lat,lon,[m.upper() for m in MONTHS],
                f"{a.product.upper()} | class {k+1:02d} {name} | 2003-2022 static climatology | strict-first/usable-fallback | Cv>0.001",
                root/"by-vegetation-class"/f"{base}_veg-class-{k+1:02d}-{name}_all-12-calendar-months_global.png",
                inventory,3,4,vmin,vmax,cmap)
        # Every month, all fourteen vegetation classes.
        for month in range(12):
            panels(static[month],lat,lon,[f"{k+1:02d} {name}" for k,name in enumerate(CLASSES)],
                f"{a.product.upper()} | {MONTHS[month].upper()} | all 14 vegetation classes | 2003-2022 static climatology | Cv>0.001",
                root/"by-calendar-month"/f"{base}_calendar-month-{month+1:02d}-{MONTHS[month]}_all-14-vegetation-classes_global.png",
                inventory,4,4,vmin,vmax,cmap)
        # Cv-weighted grid-cell climatology and regional seasonal detail.
        weighted=np.nansum(np.where(np.isfinite(static),static,0)*cv[None,:,:,:],axis=1)
        support=np.sum(cv[None,:,:,:]*(np.isfinite(static)),axis=1)
        weighted=np.divide(weighted,support,out=np.full_like(weighted,np.nan),where=support>0)
        panels(weighted,lat,lon,[m.upper() for m in MONTHS],
            f"Cv-weighted {a.product.upper()} | all vegetation classes | 2003-2022 static climatology | Cv>0.001",
            root/"global"/f"{base}_cv-weighted-gridcell_all-12-calendar-months_global.png",inventory,3,4,vmin,vmax,cmap)
        seasons=(0,3,6,9)
        for region,extent in REGIONS.items():
            panels(weighted[list(seasons)],lat,lon,[MONTHS[i].upper() for i in seasons],
                f"Cv-weighted {a.product.upper()} | {region} | representative seasons | 2003-2022 | Cv>0.001",
                root/"regional"/f"{base}_cv-weighted-gridcell_representative-months-01-04-07-10_region-{region}.png",
                inventory,2,2,vmin,vmax,cmap,extent)
    # Gap-fill provenance at the same plotting grid.
    categories=((0,6),(6,), (1,), (2,), (3,)); labels=("all accepted direct observations (strict + usable)","usable fallback subset","same-cell climatology","same-class neighbour","global class-month median")
    class_counts=np.zeros((14,len(categories)),dtype="i8"); weighted_maps=np.zeros((len(categories),len(lat),len(lon)),dtype="f8"); weight_sum=np.zeros((len(lat),len(lon)),dtype="f8")
    with netCDF4.Dataset(a.dynamic) as ds:
        for k in range(14):
            counts=np.zeros((len(categories),len(lat),len(lon)),dtype="u2")
            active_count=np.zeros((len(lat),len(lon)),dtype="u2")
            for t in range(240):
                flags=np.asarray(ds["gapfill_flag"][t,k,::s,::s])
                active=flags!=255; active_count += active
                for i,codes in enumerate(categories): counts[i] += np.isin(flags,codes)
            class_counts[k]=counts.sum(axis=(1,2))
            fractions=np.divide(counts,active_count,out=np.zeros(counts.shape,dtype="f4"),where=active_count>0)
            weight=cv[k]*(active_count>0); weighted_maps += fractions*weight; weight_sum += weight
    weighted_maps=np.divide(weighted_maps,weight_sum,out=np.full(weighted_maps.shape,np.nan),where=weight_sum>0)
    panels(weighted_maps,lat,lon,labels,
        f"{a.product.upper()} gap-fill provenance fraction | 2003-2022 | strict-first/usable-fallback | Cv>0.001",
        root/"gapfill-provenance"/f"{a.product}_dynamic-monthly_2003-2022_gapfill-provenance-fractions_cv-weighted_global.png",
        inventory,2,3,0,1,"magma")
    totals=class_counts.sum(axis=1,keepdims=True); fractions=np.divide(class_counts,totals,out=np.zeros_like(class_counts,dtype="f8"),where=totals>0)
    fig,ax=plt.subplots(figsize=(14,6)); bottom=np.zeros(14)
    for i,label in enumerate(labels): ax.bar(np.arange(14),fractions[:,i],bottom=bottom,label=label); bottom+=fractions[:,i]
    ax.set_xticks(np.arange(14),[f"{i+1:02d}\n{n}" for i,n in enumerate(CLASSES)],rotation=45,ha="right")
    ax.set_ylabel("Fraction of active class-month-grid slots"); ax.set_ylim(0,1); ax.legend(ncol=3,fontsize=8)
    ax.set_title(f"{a.product.upper()} gap-fill provenance by vegetation class | 2003-2022 | Cv>0.001")
    save(fig,root/"gapfill-provenance"/f"{a.product}_dynamic-monthly_2003-2022_gapfill-provenance-stacked-fraction_by-all-14-vegetation-classes.png",inventory)
    report={"status":"final_acceptance_figure_inventory","product":a.product,"figure_count":len(inventory),
        "stride":s,"figures":inventory,"coverage":{"vegetation_classes":14,"calendar_months":12,
        "regions":list(REGIONS),"gapfill_categories":labels}}
    a.report.parent.mkdir(parents=True,exist_ok=True); a.report.write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__": main()
