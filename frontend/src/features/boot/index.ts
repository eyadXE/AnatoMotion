import type { FeatureModule } from '../../core/registry';
import { BootScreen } from './BootScreen';

export const bootModule: FeatureModule = { id: 'boot', routes: [{ name: 'boot', component: BootScreen }] };
