import type { FeatureModule } from '../../core/registry';
import { ViewerScreen } from './ViewerScreen';

export const viewerModule: FeatureModule = { id: 'viewer', routes: [{ name: 'viewer', component: ViewerScreen }] };
