"use client"

import { FormEvent, useCallback, useEffect, useRef, useState } from "react"
import styles from "./barcodeScanner.module.css"

type DetectedBarcode = { rawValue: string }
type BarcodeDetectorLike = { detect: (source: HTMLVideoElement) => Promise<DetectedBarcode[]> }
type BarcodeDetectorConstructor = new (options?: { formats?: string[] }) => BarcodeDetectorLike

type BarcodeScannerProps = {
  onBarcode: (barcode: string) => void
  busy?: boolean
  buttonLabel?: string
  inputId?: string
  helpText?: string
}

/**
 * Manual barcode entry plus camera scanning where the browser supports the
 * BarcodeDetector API. The camera is always stopped when a code is read or the
 * component unmounts, so the device light does not stay on.
 */
export function BarcodeScanner({
  onBarcode,
  busy = false,
  buttonLabel = "Find book",
  inputId = "barcode",
  helpText = "Scan the QR label on the book, or type the barcode printed under it.",
}: BarcodeScannerProps) {
  const [barcode, setBarcode] = useState("")
  const [scanning, setScanning] = useState(false)
  const [cameraError, setCameraError] = useState("")
  const videoRef = useRef<HTMLVideoElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const detectorRef = useRef<BarcodeDetectorLike | null>(null)
  const frameRef = useRef<number | null>(null)

  const stopCamera = useCallback(() => {
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current)
      frameRef.current = null
    }
    detectorRef.current = null
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
    setScanning(false)
  }, [])

  useEffect(() => stopCamera, [stopCamera])

  async function startCamera() {
    setCameraError("")
    const Detector = (window as unknown as { BarcodeDetector?: BarcodeDetectorConstructor })
      .BarcodeDetector
    if (!Detector) {
      setCameraError(
        "Camera scanning is not supported in this browser. Type the barcode below instead."
      )
      return
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("This device has no camera available. Type the barcode below instead.")
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
      })
      streamRef.current = stream
      const video = videoRef.current
      if (video) {
        video.srcObject = stream
        await video.play()
      }
      detectorRef.current = new Detector({ formats: ["qr_code", "code_128", "ean_13"] })
      setScanning(true)

      const tick = async () => {
        const currentVideo = videoRef.current
        const detector = detectorRef.current
        if (!currentVideo || !detector) return
        try {
          const codes = await detector.detect(currentVideo)
          const value = codes[0]?.rawValue?.trim()
          if (value) {
            stopCamera()
            setBarcode(value)
            onBarcode(value)
            return
          }
        } catch {
          // A frame that cannot be read is normal; try the next one.
        }
        frameRef.current = requestAnimationFrame(() => void tick())
      }
      frameRef.current = requestAnimationFrame(() => void tick())
    } catch {
      stopCamera()
      setCameraError(
        "Camera permission was denied or the camera is in use. Type the barcode below instead."
      )
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = barcode.trim()
    if (value) onBarcode(value)
  }

  return (
    <div className={styles.scan}>
      <form className={styles.form} onSubmit={onSubmit}>
        <label htmlFor={inputId}>Barcode</label>
        <div className={styles.row}>
          <input
            id={inputId}
            value={barcode}
            onChange={(event) => setBarcode(event.target.value)}
            placeholder="e.g. PI-AB12CD34EF56"
            autoComplete="off"
            inputMode="text"
            disabled={busy}
          />
          <button type="submit" className="button button--dark" disabled={busy || !barcode.trim()}>
            {busy ? "Working…" : buttonLabel}
          </button>
          <button
            type="button"
            className="button button--dark"
            onClick={() => void startCamera()}
            disabled={busy || scanning}
          >
            {scanning ? "Scanning…" : "Use camera"}
          </button>
        </div>
        <p className={styles.help}>{helpText}</p>
      </form>

      <video
        ref={videoRef}
        className={styles.video}
        autoPlay
        playsInline
        muted
        hidden={!scanning}
        aria-label="Camera preview"
      />
      {scanning ? (
        <button type="button" className="button button--dark" onClick={stopCamera}>
          Stop camera
        </button>
      ) : null}
      {cameraError ? (
        <p role="alert" className={styles.alert}>
          {cameraError}
        </p>
      ) : null}
    </div>
  )
}
