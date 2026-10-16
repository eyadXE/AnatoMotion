import type { FeatureModule } from '../../core/registry';
import { AboutScreen } from './AboutScreen';

export const aboutModule: FeatureModule = { id: 'about', routes: [{ name: 'about', component: AboutScreen }] };
