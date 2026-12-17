# Ensaver — E-Summit Working Prototype

**Ensaver** helps businesses spend less on electricity and cause less pollution across two environments:
1. **Ensaver Sites (Buildings)** — A fitness tracker for commercial electricity (cold storages, hotels, hospitals) that diagnoses hidden waste and explains exact rupee savings in plain English.
2. **Ensaver Compute (Cloud)** — A carbon- and cost-aware scheduler that moves flexible AI/batch workloads to cheaper, cleaner regions and off-peak hours while finishing strictly before their deadline.

Both products run on one unified 4-step engine:
**Measure Usage → Find Waste → Shift or Fix It → Prove the Savings**

---

## Quick Start (Zero Dependencies Required)

Runs on **Python 3.11+ standard library only** — works 100% offline during your pitch.

- **Windows:** Double-click `START_ENSAVER.bat`
- **Terminal:**
  ```powershell
  python run_ensaver.py
  ```
  Then open **http://127.0.0.1:8765** in your browser.

---

## 2-Minute Judge Demo Flow

1. **Overview Tab ("One Idea")**
   - Show combined monthly savings and CO₂ avoided across buildings + cloud.
   - Walk judges through the **4-Step Ensaver Flywheel** showing why Sites and Compute are one unified company.

2. **Ensaver Sites Tab (Buildings)**
   - Select **Cold Storage (Pune)** and point out the plain-English alert: *"Your Cold Room Compressor #2 is using 36% more power than normal..., and fixing it will save you Rs 40,000+ a month."*
   - Click **"Simulate Fix"** on the alert and watch the 24-hour load curve drop onto the healthy baseline and the Fitness Score jump!
   - Optional live proof: click **"Upload Meter CSV"** and select `sample_csv/hospital_telemetry.csv` to show real-time CSV parsing & waste detection.

3. **Ensaver Compute Tab (Cloud)**
   - Show how running an 8x H100 job immediately in `Mumbai (India)` (coal-heavy) compares against shifting it within an 18-hour deadline to `Stockholm` or `Hyderabad` solar window.
   - Change **Data Residency** to *India Regions Only* or adjust the **Deadline** slider and click **"Schedule & Add to Queue"** to watch the optimizer place the job into the greenest slot before its red deadline marker.

4. **Business Model & Proof Tab**
   - Adjust the **Buildings Gain-Share / Flat Monthly Fee** and **Cloud 10–15% Savings Share** sliders.
   - Highlight the **ROI bar** ("Customers pay because we save them 5–7x more than we charge") and the **M&V Audit Ledger**.
