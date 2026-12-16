import type { FeatureModule } from '../../core/registry';
import { SignInScreen } from './SignInScreen';

export const signinModule: FeatureModule = { id: 'signin', routes: [{ name: 'signin', component: SignInScreen }] };
