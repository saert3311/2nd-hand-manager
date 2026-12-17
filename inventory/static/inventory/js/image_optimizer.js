(function (global) {
  'use strict';

  const DEFAULT_MAX_DIMENSION = 2560;
  const DEFAULT_WEBP_QUALITY = 0.82;
  const FALLBACK_JPEG_QUALITY = 0.85;
  const PROBE_SIZE = 16;

  function releaseCanvas(canvas) {
    if (canvas) {
      canvas.width = 0;
      canvas.height = 0;
    }
  }

  /**
   * Samples alpha across a small downscaled probe canvas to detect
   * GPU-dropped or detached-bitmap transparent renders before export.
   */
  function isCanvasBlankTransparent(canvas) {
    if (!canvas || canvas.width <= 0 || canvas.height <= 0) {
      return true;
    }
    const probe = document.createElement('canvas');
    probe.width = PROBE_SIZE;
    probe.height = PROBE_SIZE;
    try {
      const probeCtx = probe.getContext('2d', { willReadFrequently: true });
      if (!probeCtx) {
        return false;
      }
      probeCtx.clearRect(0, 0, PROBE_SIZE, PROBE_SIZE);
      probeCtx.drawImage(canvas, 0, 0, PROBE_SIZE, PROBE_SIZE);
      const data = probeCtx.getImageData(0, 0, PROBE_SIZE, PROBE_SIZE).data;
      for (let i = 3; i < data.length; i += 4) {
        if (data[i] > 0) {
          return false;
        }
      }
      return true;
    } catch (err) {
      console.warn('Canvas blankness probe failed:', err);
      return false;
    } finally {
      releaseCanvas(probe);
    }
  }

  function exportCanvasToBlob(canvas, quality) {
    const webpQuality = (typeof quality === 'number') ? quality : DEFAULT_WEBP_QUALITY;
    return new Promise((resolve) => {
      try {
        canvas.toBlob((b) => {
          if (b && b.type === 'image/webp' && b.size > 0) {
            resolve(b);
          } else {
            canvas.toBlob((fallbackBlob) => {
              resolve(fallbackBlob && fallbackBlob.size > 0 ? fallbackBlob : null);
            }, 'image/jpeg', FALLBACK_JPEG_QUALITY);
          }
        }, 'image/webp', webpQuality);
      } catch (err) {
        console.warn('Canvas toBlob failed:', err);
        resolve(null);
      }
    });
  }

  async function renderSourceToBlob(source, width, height, maxDimension, quality) {
    if (!source || !width || !height || width <= 0 || height <= 0) {
      return null;
    }
    const cap = maxDimension || DEFAULT_MAX_DIMENSION;
    let targetWidth = width;
    let targetHeight = height;
    if (width > cap || height > cap) {
      if (width >= height) {
        targetWidth = cap;
        targetHeight = Math.max(1, Math.round((height * cap) / width));
      } else {
        targetHeight = cap;
        targetWidth = Math.max(1, Math.round((width * cap) / height));
      }
    }

    const canvas = document.createElement('canvas');
    canvas.width = targetWidth;
    canvas.height = targetHeight;
    try {
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) {
        return null;
      }
      ctx.drawImage(source, 0, 0, targetWidth, targetHeight);
      if (isCanvasBlankTransparent(canvas)) {
        console.warn('Rendered canvas appears completely transparent; rejecting blank export.');
        return null;
      }
      const blob = await exportCanvasToBlob(canvas, quality);
      if (!blob || blob.size <= 0) {
        return null;
      }
      return blob;
    } finally {
      releaseCanvas(canvas);
    }
  }

  async function compressWithImageBitmap(file, maxDimension, quality) {
    if (typeof createImageBitmap !== 'function') {
      return null;
    }
    let bitmap = null;
    try {
      bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
      return await renderSourceToBlob(bitmap, bitmap.width, bitmap.height, maxDimension, quality);
    } catch (err) {
      console.warn('ImageBitmap compression attempt failed, trying fallback:', err);
      return null;
    } finally {
      if (bitmap && typeof bitmap.close === 'function') {
        bitmap.close();
      }
    }
  }

  async function compressWithImageElement(file, maxDimension, quality) {
    const objUrl = URL.createObjectURL(file);
    try {
      const img = await new Promise((resolve, reject) => {
        const el = new Image();
        el.onload = () => resolve(el);
        el.onerror = (err) => reject(err);
        el.src = objUrl;
      });
      if (typeof img.decode === 'function') {
        try {
          await img.decode();
        } catch (_) {
          // Proceed with onload dimensions if decode() rejects on partial metadata
        }
      }
      const w = img.naturalWidth || img.width;
      const h = img.naturalHeight || img.height;
      return await renderSourceToBlob(img, w, h, maxDimension, quality);
    } catch (err) {
      console.warn('HTMLImageElement compression attempt failed:', err);
      return null;
    } finally {
      URL.revokeObjectURL(objUrl);
    }
  }

  function buildFileFromBlob(blob, originalName, suffix) {
    const baseName = originalName || 'photo.webp';
    const cleanStem = baseName.replace(/\.[^/.]+$/, '').replace(/[^a-zA-Z0-9_\-]/g, '_') || 'photo';
    const ext = (blob && blob.type === 'image/webp') ? '.webp' : '.jpg';
    const nameSuffix = suffix || '';
    return new File([blob], `${cleanStem}${nameSuffix}${ext}`, {
      type: blob.type,
      lastModified: Date.now(),
    });
  }

  async function compressImageFile(file, maxDimension, quality) {
    if (!file || !file.type || !file.type.startsWith('image/')) {
      return file;
    }
    if (file.type === 'image/svg+xml' || file.type === 'image/gif') {
      return file;
    }

    const cap = maxDimension || DEFAULT_MAX_DIMENSION;
    const webpQuality = (typeof quality === 'number') ? quality : DEFAULT_WEBP_QUALITY;

    try {
      let blob = await compressWithImageBitmap(file, cap, webpQuality);
      if (!blob) {
        blob = await compressWithImageElement(file, cap, webpQuality);
      }
      if (!blob || blob.size <= 0) {
        console.warn('Client-side image optimization produced empty output; keeping original file.');
        return file;
      }

      return buildFileFromBlob(blob, file.name, '_opt');
    } catch (err) {
      console.warn('Client-side image optimization error, using original file:', err);
      return file;
    }
  }

  async function exportCroppedCanvas(canvas, quality) {
    if (!canvas) {
      return null;
    }
    try {
      if (isCanvasBlankTransparent(canvas)) {
        console.warn('Cropped canvas appears completely transparent; aborting export.');
        return null;
      }
      const blob = await exportCanvasToBlob(canvas, quality);
      return (blob && blob.size > 0) ? blob : null;
    } finally {
      releaseCanvas(canvas);
    }
  }

  global.InventoryImageOptimizer = {
    isCanvasBlankTransparent,
    exportCanvasToBlob,
    buildFileFromBlob,
    compressImageFile,
    exportCroppedCanvas,
  };
})(window);
