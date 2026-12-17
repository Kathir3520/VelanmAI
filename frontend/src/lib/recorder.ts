/** Hold-to-speak recorder using the browser MediaRecorder. */
export class Recorder {
  private rec: MediaRecorder | null = null
  private chunks: Blob[] = []
  private stream: MediaStream | null = null
  private timer: number | undefined

  async start(maxMs = 60000) {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    this.chunks = []
    this.rec = new MediaRecorder(this.stream)
    this.rec.ondataavailable = (e) => e.data.size && this.chunks.push(e.data)
    this.rec.start()
    this.timer = window.setTimeout(() => this.rec?.state === 'recording' && this.rec.stop(), maxMs)
  }

  stop(): Promise<Blob> {
    return new Promise((resolve) => {
      if (!this.rec) return resolve(new Blob())
      this.rec.onstop = () => {
        clearTimeout(this.timer)
        this.stream?.getTracks().forEach((t) => t.stop())
        resolve(new Blob(this.chunks, { type: this.rec?.mimeType || 'audio/webm' }))
      }
      if (this.rec.state === 'recording') this.rec.stop(); else this.rec.onstop?.(new Event('stop'))
    })
  }
}
