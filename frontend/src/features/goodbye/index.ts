import type { FeatureModule } from '../../core/registry';
import { GoodbyeScreen } from './GoodbyeScreen';

export const goodbyeModule: FeatureModule = { id: 'goodbye', routes: [{ name: 'goodbye', component: GoodbyeScreen }] };
