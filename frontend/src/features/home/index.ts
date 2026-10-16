import type { FeatureModule } from '../../core/registry';
import { HomeScreen } from './HomeScreen';

export const homeModule: FeatureModule = { id: 'home', routes: [{ name: 'home', component: HomeScreen }] };
