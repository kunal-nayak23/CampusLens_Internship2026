import { useEffect, useRef, useState } from "react";
import Icon from "./Icons.jsx";
import Spinner from "./Spinner.jsx";

export function describeCameraError(e) {
  switch (e?.name) {
    case "NotAllowedError":
    case "PermissionDeniedError":
      return "Camera permission was denied. Allow camera access for this site in your browser settings, or upload a photo instead.";
    case "NotFoundError":
    case "DevicesNotFoundError":
      return "No camera was found on this device. You can upload a photo instead.";
    case "NotReadableError":
    case "TrackStartError":
      return "The camera is in use by another app or could not be started. Close other apps using it and try again.";
    case "OverconstrainedError":
      return "This camera does not support the requested settings.";
    case "SecurityError":
      return "The browser blocked camera access on this page. Camera access needs HTTPS or localhost.";
    default:
      return "The camera could not be started. You can upload a photo instead.";
  }
}

/** Live camera preview with a "Take photo" button. Calls onCapture(File) with a JPEG. */
export default function CameraCapture({ onCapture, onClose }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const nativeRef = useRef(null);
  const [state, setState] = useState("starting"); // starting | live | error
  const [error, setError] = useState("");

  const stop = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setError("Live camera is not available in this browser or on this connection (it needs HTTPS or localhost). You can still take a photo with your phone's camera app below, or upload one.");
        setState("error");
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } },
          audio: false,
        });
        if (cancelled) { stream.getTracks().forEach((t) => t.stop()); return; }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play?.().catch(() => {});
        }
        setState("live");
      } catch (e) {
        if (cancelled) return;
        setError(describeCameraError(e));
        setState("error");
      }
    })();
    return () => { cancelled = true; stop(); };
  }, []);

  function takePhoto() {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) {
      setError("The camera is not ready yet. Wait a moment and try again.");
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (!blob) { setError("Could not capture the photo. Please try again."); return; }
      const file = new File([blob], `camera-${Date.now()}.jpg`, { type: "image/jpeg" });
      stop();
      onCapture(file);
    }, "image/jpeg", 0.92);
  }

  return (
    <div className="camera" role="group" aria-label="Camera">
      {state !== "error" && (
        <div className="camera-view">
          <video ref={videoRef} playsInline muted autoPlay aria-label="Live camera preview" />
          {state === "starting" && <p className="camera-wait"><Spinner label="Starting camera" /> Starting camera… allow access if your browser asks.</p>}
        </div>
      )}
      {error && <p className="field-errors" role="alert">{error}</p>}
      <div className="camera-actions">
        {state === "live" && (
          <button type="button" className="btn btn-primary" onClick={takePhoto}><Icon name="camera" size={18} /> Take photo</button>
        )}
        {state === "error" && (
          <>
            <button type="button" className="btn btn-secondary" onClick={() => nativeRef.current?.click()}>
              <Icon name="camera" size={18} /> Open phone camera / choose photo
            </button>
            <input ref={nativeRef} type="file" accept="image/*" capture="environment" hidden
              onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onCapture(f); }} />
          </>
        )}
        <button type="button" className="btn btn-ghost" onClick={() => { stop(); onClose(); }}>Cancel</button>
      </div>
    </div>
  );
}
