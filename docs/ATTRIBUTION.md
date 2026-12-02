# Assets and dependencies

The public clip, *Drone flight over park.webm*, was created by ThePlatypusofDoom and is licensed CC BY-SA 4.0. The asset script downloads the unmodified file separately and checks the recorded SHA-256. The application displays the original clip. It resizes individual frames when sending them to the local vision runtime. [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Drone_flight_over_park.webm) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

The CPU test uses SmolVLM2 256M Video Instruct, GGUF Q4_K_M with the Q8_0 projector, under Apache 2.0. The Windows CPU runtime is llama.cpp build 12925 under MIT. The binaries and weights are acquired separately. [Model repository](https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF) · [llama.cpp license](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE)

Licenses below come from metadata in the tested environment. Automated pinning is in the requirements files. Transitive libraries retain their own license notices. No dependency source or binaries are packaged with SentinelIQ.

| Dependency | Tested version | License |
| --- | --- | --- |
| FastAPI | 0.165.0 | MIT |
| Uvicorn | 0.55.0 | BSD-3-Clause |
| OpenCV Python headless | 5.1.0.95 | Apache 2.0, bundled components have separate notices |
| LangChain / LangChain Core | 1.5.2 / 1.8.5 | MIT |
| Pydantic | 2.14.4 | MIT |
| tzdata | 2026.6 | Apache 2.0 |
| pytest | 9.2.0 | MIT |
| ReportLab | 5.1.3 | BSD license |
| PyMuPDF | 2.2 | Dual AGPL 3.0 or commercial, used for local PDF verification |

The simulated patrols and the separate PatrolBench challenge labels were authored for this submission, with AI assistance documented in the development log. [AI-assisted development log](../AI_LOG.md)

The controlled audit uses *ClosedRoad.jpg* by JohnM under CC BY-SA 3.0. The source photograph is downloaded locally, transcoded to a one-frame MP4 and resized for the model. Its driveway label and camera pose are simulated. The media is acquired separately and stays outside the review archive. [Wikimedia Commons source](https://commons.wikimedia.org/wiki/File:ClosedRoad.jpg) · [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)
