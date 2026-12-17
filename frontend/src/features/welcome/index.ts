import type { FeatureModule } from '../../core/registry';
import { WelcomeScreen } from './WelcomeScreen';

export const welcomeModule: FeatureModule = {
  id: 'welcome',
  routes: [{ name: 'welcome', component: WelcomeScreen }],
};
