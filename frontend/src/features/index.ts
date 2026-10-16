/** Every feature module. Adding a feature = a folder + one line here (SPEC §6.4). */
import { registerModules } from '../core/registry';
import { aboutModule } from './about';
import { bootModule } from './boot';
import { calibrationModule } from './calibration';
import { goodbyeModule } from './goodbye';
import { homeModule } from './home';
import { infoModule } from './info';
import { libraryModule } from './library';
import { settingsModule } from './settings';
import { tutorialModule } from './tutorial';
import { viewerModule } from './viewer';

registerModules([
  bootModule,
  calibrationModule,
  homeModule,
  libraryModule,
  viewerModule,
  infoModule,
  tutorialModule,
  settingsModule,
  aboutModule,
  goodbyeModule,
]);
