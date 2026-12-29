"""Create seasonal optical composites from verified, quality-masked local observations."""

import hashlib
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.shutil import copy as copy_raster

from .baseline import metric_crs
from .contracts import Manifest
from .optical import BANDS, NODATA, grid, reflectance, windows
from .pipeline import file_hash, publish_file


def compose(manifest_path, input_dir, start, end, min_observations, output):
    if start > end:
        raise ValueError("composite start date is after its end date")
    if output.suffix.lower() not in {".tif", ".tiff"}:
        raise ValueError("optical output must end with .tif or .tiff")

    payload = manifest_path.read_bytes()
    assets = Manifest.model_validate_json(payload).assets
    if not 1 <= min_observations <= len(assets):
        raise ValueError("minimum observations must be between one and the number of assets")
    if len({asset.rights for asset in assets}) != 1:
        raise ValueError("composite assets must have the same approved or synthetic classification")
    if len({asset.acquisition_start for asset in assets}) != len(assets) or len(
        {asset.sha256 for asset in assets}
    ) != len(assets):
        raise ValueError("composite requires distinct acquisition days and source checksums")

    assets.sort(key=lambda asset: asset.asset_id)
    input_dir = input_dir.resolve(strict=True)
    paths = []
    for asset in assets:
        if asset.rights not in {"approved", "synthetic"} or "baseline" not in asset.allowed_uses:
            raise ValueError(f"optical baseline use has not been authorized for {asset.asset_id}")
        if (
            asset.acquisition_start is None
            or asset.acquisition_start != asset.acquisition_end
            or not start <= asset.acquisition_start <= end
        ):
            raise ValueError(f"asset {asset.asset_id} needs a single acquisition day in the window")
        path = (input_dir / asset.filename).resolve(strict=True)
        if path.parent != input_dir or not path.is_file() or file_hash(path) != asset.sha256:
            raise ValueError(f"local asset or checksum mismatch for {asset.asset_id}")
        paths.append(path)

    with rasterio.Env(GDAL_PAM_ENABLED="NO"), ExitStack() as stack:
        scenes = [stack.enter_context(rasterio.open(path, driver="GTiff")) for path in paths]
        template = scenes[0]
        for scene, path in zip(scenes, paths, strict=True):
            if {Path(name).resolve() for name in scene.files} != {path}:
                raise ValueError("optical inputs must be self-contained GeoTIFFs")
            if scene.descriptions != BANDS:
                raise ValueError("optical inputs require bands named nir, swir2 and valid")
            if scene.scales != (1.0, 1.0, 1.0) or scene.offsets != (0.0, 0.0, 0.0):
                raise ValueError(
                    "optical inputs must contain decoded reflectance and a binary mask"
                )
            if scene.crs is None or grid(scene) != grid(template):
                raise ValueError("optical inputs must have the same CRS, grid and extent")
        metric_crs(template.crs)

        output.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(
            stack.enter_context(TemporaryDirectory(prefix=".titrate-", dir=output.parent))
        )
        raw = staging / "composite.tif"
        cog = staging / "composite-cog.tif"
        with rasterio.open(
            raw,
            "w",
            driver="GTiff",
            width=template.width,
            height=template.height,
            count=3,
            dtype="float32",
            crs=template.crs,
            transform=template.transform,
            nodata=NODATA,
        ) as destination:
            valid_pixels = 0
            for window in windows(template, size=256):
                samples = []
                for scene in scenes:
                    bands, valid = reflectance(scene, window)
                    samples.append(np.where(valid, bands, np.nan))
                values = np.stack(samples)
                usable = np.isfinite(values[:, 0]).sum(axis=0) >= min_observations
                result = np.full((3, *usable.shape), NODATA, dtype="float32")
                if usable.any():
                    result[:2, usable] = np.nanmedian(values[:, :, usable], axis=0)
                result[2] = usable
                destination.write(result, window=window)
                valid_pixels += int(usable.sum())

            destination.descriptions = BANDS
            destination.update_tags(
                schema_version=1,
                result_kind="optical_median_composite",
                observation_start=start.isoformat(),
                observation_end=end.isoformat(),
                first_acquisition=min(asset.acquisition_start for asset in assets).isoformat(),
                last_acquisition=max(asset.acquisition_end for asset in assets).isoformat(),
                manifest_sha256=hashlib.sha256(payload).hexdigest(),
                input_count=len(assets),
                min_observations=min_observations,
                synthetic=str(assets[0].rights == "synthetic").lower(),
                valid_pixels=valid_pixels,
                total_pixels=template.height * template.width,
            )

        copy_raster(raw, cog, driver="COG", compress="DEFLATE", resampling="nearest")
        for path, asset in zip(paths, assets, strict=True):
            if file_hash(path) != asset.sha256:
                raise ValueError(f"input changed during compositing for {asset.asset_id}")
        publish_file(cog, output)
    return output
