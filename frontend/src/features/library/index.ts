import type { FeatureModule } from '../../core/registry';
import { LibraryScreen } from './LibraryScreen';

export const libraryModule: FeatureModule = { id: 'library', routes: [{ name: 'library', component: LibraryScreen }] };
