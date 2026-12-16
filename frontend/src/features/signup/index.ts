import type { FeatureModule } from '../../core/registry';
import { SignUpScreen } from './SignUpScreen';

export const signupModule: FeatureModule = { id: 'signup', routes: [{ name: 'signup', component: SignUpScreen }] };
