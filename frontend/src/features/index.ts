/** Every feature module. Adding a feature = a folder + one line here (SPEC §6.4). */
import { registerModules } from '../core/registry';
import { aboutModule } from './about';
import { bootModule } from './boot';
import { calibrationModule } from './calibration';
import { consoleModule } from './console';
import { goodbyeModule } from './goodbye';
import { homeModule } from './home';
import { infoModule } from './info';
import { libraryModule } from './library';
import { quizModule } from './quiz';
import { settingsModule } from './settings';
import { signinModule } from './signin';
import { signupModule } from './signup';
import { tutorialModule } from './tutorial';
import { viewerModule } from './viewer';

registerModules([
  // desk stage (keyboard, camera closed)
  signinModule,
  signupModule,
  consoleModule,
  // study stage (pen + gestures, camera open)
  bootModule,
  calibrationModule,
  homeModule,
  libraryModule,
  viewerModule,
  infoModule,
  quizModule,
  tutorialModule,
  settingsModule,
  aboutModule,
  goodbyeModule,
]);
