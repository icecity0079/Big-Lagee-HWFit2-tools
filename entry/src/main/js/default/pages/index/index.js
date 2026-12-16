import router from '@system.router';
import storage from '@system.storage';
import { BOOKS } from '../../common/books/books.js';
import { CLIP, FRAMES } from '../../common/frames/manifest.js';
import { listDynamic } from '../../common/importer.js';

export default {
  data: {
    bookCount: 0,
    frameCount: 0,
    fps: 8,
    dynCount: 0
  },

  onInit() {
    this.bookCount = BOOKS.length;
    this.frameCount = FRAMES.length;
    this.fps = CLIP.fps;
  },

  onShow() {
    const self = this;
    listDynamic(storage, function (arr) {
      self.dynCount = arr.length;
    });
  },

  goReader() {
    router.replace({ uri: 'pages/reader/reader' });
  },

  goImport() {
    router.replace({ uri: 'pages/import/import' });
  },

  goPlayer() {
    router.replace({ uri: 'pages/player/player' });
  },

  goDiag() {
    router.replace({ uri: 'pages/diag/diag' });
  }
}
