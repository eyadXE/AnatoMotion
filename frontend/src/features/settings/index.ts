import type { FeatureModule } from '../../core/registry';
import { SettingsScreen } from './SettingsScreen';

export const settingsModule: FeatureModule = { id: 'settings', routes: [{ name: 'settings', component: SettingsScreen }] };
