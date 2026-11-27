import {Config} from '@remotion/cli/config';
Config.setVideoImageFormat('jpeg');
Config.overrideWebpackConfig((c) => c);

// GPU local: Chromium ANGLE e NVENC quando disponíveis.
Config.setChromiumOpenGlRenderer('angle');
Config.setHardwareAcceleration('if-possible');
