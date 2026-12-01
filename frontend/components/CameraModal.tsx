"use client";

import React, { useEffect, useRef, useState } from "react";

interface CameraModalProps {
  isOpen: boolean;
  onClose: () => void;
  onCapture: (file: File) => void;
  slotName: string;
}

export function CameraModal({ isOpen, onClose, onCapture, slotName }: CameraModalProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) {
      if (stream) {
        stream.getTracks().forEach((t) => t.stop());
        setStream(null);
      }
      return;
    }

    let activeStream: MediaStream | null = null;
    navigator.mediaDevices
      ?.getUserMedia({
        video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      })
      .then((s) => {
        activeStream = s;
        setStream(s);
        if (videoRef.current) {
          videoRef.current.srcObject = s;
        }
      })
      .catch((err) => {
        console.warn("Camera access error:", err);
        setErrorMsg("Camera access is not permitted or unsupported on this device. Please use file upload.");
      });

    return () => {
      if (activeStream) {
        activeStream.getTracks().forEach((t) => t.stop());
      }
    };
  }, [isOpen]);

  if (!isOpen) return null;

  function takePhoto() {
    if (!videoRef.current) return;
    const video = videoRef.current;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], `${slotName}-camera.jpg`, { type: "image/jpeg" });
        onCapture(file);
        onClose();
      },
      "image/jpeg",
      0.92
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="glass max-w-lg w-full p-6 text-ink relative">
        <div className="flex justify-between items-center mb-4">
          <h3 className="text-xl font-bold font-serif text-ink">Take {slotName} Photo</h3>
          <button
            onClick={onClose}
            className="text-muted hover:text-ink text-2xl font-bold leading-none cursor-pointer"
            aria-label="Close"
          >
            &times;
          </button>
        </div>

        {errorMsg ? (
          <div className="p-4 bg-rose/10 border border-rose/30 text-rose text-sm mb-4">
            {errorMsg}
          </div>
        ) : (
          <div className="relative aspect-[4/3] bg-ink/10 overflow-hidden mb-4 border border-ink/20">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full object-cover -scale-x-100"
            />
            <div className="absolute inset-0 pointer-events-none border-2 border-dashed border-rose/40 m-6 flex items-center justify-center">
              <span className="text-xs text-rose/80 font-mono tracking-widest bg-paper/80 px-2 py-1">
                CENTER FACE
              </span>
            </div>
          </div>
        )}

        <div className="flex gap-3 justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 border border-ink/40 text-sm font-medium hover:bg-ink/5 cursor-pointer"
          >
            Cancel
          </button>
          {!errorMsg && (
            <button
              type="button"
              onClick={takePhoto}
              className="px-6 py-2 bg-rose text-white text-sm font-semibold hover:bg-rose/90 transition-colors cursor-pointer"
              style={{
                clipPath:
                  "polygon(0 0, calc(100% - 9px) 0, 100% 9px, 100% 100%, 9px 100%, 0 calc(100% - 9px))",
              }}
            >
              Snap Photo
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
