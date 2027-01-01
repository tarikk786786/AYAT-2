# AYAT Hardware Profile & Resource Targets

- **Low-end baseline (not a fixed target)**:
  - CPU: Intel Core i5 3rd generation
  - RAM: 8 GB
  - GPU: 1 GB (no dedicated GPU inference required)
  - OS: Windows PC
  - Storage: Limited
- **Adaptive target**: support low-end through high-end Windows PCs; choose capabilities and visual quality based on detected hardware and current resource pressure. Do not force high-end PCs into the low-end profile.
- **Optimization Targets** (measurement required; not yet demonstrated on physical target PCs):
  - Idle RAM: 150–350 MB
  - Active RAM: < 800 MB
  - Idle CPU: < 3%
  - Startup: < 5 seconds
  - Mandatory paid infrastructure: `$0`
- **Resource Governor Modes** (`core/resource_governor.py`):
  - `normal`: Full animations, standard polling
  - `balanced`: Moderate polling when system RAM >= 75% or CPU >= 60%
  - `low_power`: Reduced animations/polling when system RAM >= 85% or CPU >= 80%
  - `critical_memory`: Minimal background work when system RAM >= 92% (preserves voice, memory, security; never terminates unrelated user apps)

The current governor applies the more conservative of automatic pressure assessment and the owner-selected profile; available memory is checked in addition to percentage. High-end systems (at least 24 GB RAM and 8 logical CPUs with low measured CPU/RAM pressure) may request 45 FPS. This is an animation target, not a measured rendering benchmark. Worker/camera values are advisory unless the specific consumer enforces them; existing metrics applies animation/awareness cadence only.
