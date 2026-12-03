# CivicFix AI Citizen Reporting Guide & Photography Best Practices

## 1. Safety First
When capturing photos of road defects or municipal waste:
- Never step into active traffic lanes or stand in an unsafe roadside position.
- Take photos from a secure pedestrian footpath, curb, or sidewalk.
- Do not attempt photography while driving, cycling, or operating any vehicle.
- If an issue represents an immediate life-threatening emergency (such as a collapsed road culvert, live electrical wire, or active gas leak), immediately contact local emergency services rather than submitting a digital report.

## 2. Distance and Perspective
- Stand approximately 2 to 3 meters away from the defect or waste pile.
- Hold the camera at an angle of roughly 45 degrees to the road surface to show depth and cavity boundaries.
- Include nearby visual reference markers (such as lane markings, curb edges, or utility lids) to give municipal crews context on the scale and position of the issue.

## 3. Lighting and Environmental Conditions
- Photograph in natural daylight whenever possible.
- Avoid capturing strong camera lens glare directed into the sun.
- Avoid extreme motion blur by holding the camera steady.
- For rain-slicked roads, aim from an angle that minimizes specular water reflections over the defect.

## 4. Location Metadata and Accuracy
- Ensure your device's GPS or Location Services are enabled before taking the photo.
- The CivicFix AI platform automatically extracts EXIF GPS coordinates from photo metadata if available.
- If GPS metadata is unavailable or inaccurate, use the interactive map picker on the platform to verify the exact road junction or address.

## 5. Submission and AI Inspection Workflow
1. Upload your photo on the CivicFix AI Scanner view.
2. The system applies a 5-point Image Quality Gate (checking blur, contrast, brightness, and scene validity).
3. If the quality gate passes, the YOLO26 computer vision model detects potholes and garbage overflow, assigning confidence scores and decision tiers.
4. You can review the detection bounding boxes, add optional notes, and click "Generate Municipal Civic Report" to register the incident for municipal review.

