import type { FeatureModule } from '../../core/registry';
import { TutorialScreen } from './TutorialScreen';

export const tutorialModule: FeatureModule = { id: 'tutorial', routes: [{ name: 'tutorial', component: TutorialScreen }] };
