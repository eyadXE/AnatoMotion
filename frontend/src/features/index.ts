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
import { welcomeModule } from './welcome';
import { tutorialModule } from './tutorial';
import { viewerModule } from './viewer';

registerModules([
  // the face is the account: nothing here is typed
  welcomeModule,
  consoleModule,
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
