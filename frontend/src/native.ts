/**
 * Native bridge (Capacitor)
 * =========================
 * Thin, web-safe wrappers around the device-native capabilities used by the
 * mobile (Capacitor) build:
 *   - LumenLlama   : on-device Qwen3-VL-4B inference (the `lumen-llama` plugin)
 *   - nativeTakePhoto : native camera capture (@capacitor/camera)
 *   - nativeSaveJson  : persist an encounter to device storage (@capacitor/filesystem)
 *
 * Everything is guarded by `isNativePlatform()`, so importing this module on the
 * web is harmless: the native plugin resolves to a stub and the camera/filesystem
 * modules are only dynamically imported when actually running on a device.
 */

import { Capacitor, registerPlugin } from '@capacitor/core';

export interface LumenLlamaPlugin {
  /** Whether the native llama.cpp bridge (liblumen_llama.so) loaded. */
  isAvailable(): Promise<{ available: boolean; error: string }>;
  /** Run a single on-device multimodal inference pass. */
  generate(options: {
    modelPath: string;
    mmprojPath?: string;
    loraPath?: string;
    prompt: string;
    imagePaths?: string[];
    maxTokens?: number;
    temperature?: number;
    topK?: number;
    seed?: number;
  }): Promise<{ text: string }>;
}

export const LumenLlama = registerPlugin<LumenLlamaPlugin>('LumenLlama', {
  web: () => ({
    isAvailable: async () => ({ available: false, error: 'web platform' }),
    generate: async () => {
      throw new Error('On-device inference is only available in the native app.');
    },
  }),
});

export function isNativePlatform(): boolean {
  return Capacitor.isNativePlatform();
}

/** True only on a device where the native llama bridge actually loaded. */
export async function nativeOnDeviceAvailable(): Promise<boolean> {
  if (!isNativePlatform()) return false;
  try {
    return (await LumenLlama.isAvailable()).available;
  } catch {
    return false;
  }
}

/** Directory where prepare_mobile_models.ps1 stages the GGUF + mmproj. */
export function nativeModelDir(): string {
  return '/sdcard/Android/data/org.lumen.edge/files/models';
}

/**
 * Native camera capture. The guided assessment keeps using the web overlay feed
 * (better positioning UX, works in the Capacitor WebView); this is available for
 * any screen that wants a quick one-shot native capture.
 */
export async function nativeTakePhoto(): Promise<string | null> {
  if (!isNativePlatform()) return null;
  const { Camera, CameraResultType, CameraSource } = await import('@capacitor/camera');
  const photo = await Camera.getPhoto({
    quality: 80,
    resultType: CameraResultType.Base64,
    source: CameraSource.Camera,
    allowEditing: false,
  });
  return photo.base64String ? `data:image/jpeg;base64,${photo.base64String}` : null;
}

/** Persist an encounter (or any JSON) to the device Documents/lumen folder. */
export async function nativeSaveJson(filename: string, data: unknown): Promise<string | null> {
  if (!isNativePlatform()) return null;
  const { Filesystem, Directory, Encoding } = await import('@capacitor/filesystem');
  const res = await Filesystem.writeFile({
    path: `lumen/${filename}`,
    data: JSON.stringify(data, null, 2),
    directory: Directory.Documents,
    encoding: Encoding.UTF8,
    recursive: true,
  });
  return res.uri;
}
