import type { FeatureModule } from '../../core/registry';
import { ConsoleScreen } from './ConsoleScreen';

export const consoleModule: FeatureModule = {
  id: 'console',
  routes: [{ name: 'console', component: ConsoleScreen }],
};
