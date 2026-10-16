import type { FeatureModule } from '../../core/registry';
import { CalibrationScreen } from './CalibrationScreen';

export const calibrationModule: FeatureModule = { id: 'calibration', routes: [{ name: 'calibration', component: CalibrationScreen }] };
