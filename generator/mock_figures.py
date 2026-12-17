"""Mock prediction figures for Unit 11 (Gothic Quarter), generated BEFORE the real
held-out seeds 10-19 run exists. Every figure is watermarked as a mock prediction,
not measured data -- see proposal.md and LOG.md. Run: python mock_figures.py
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def watermark(ax, text, size=22):
    ax.text(0.5, 0.5, text, transform=ax.transAxes, ha='center', va='center',
             fontsize=size, color='#b00000', alpha=0.3, rotation=30,
             fontweight='bold', zorder=10)


def plot_predicted_holdout(path):
    """Predicted |deviation from real target| for seed 0 (real, already measured) vs
    an INVENTED mean+range for the 10 held-out seeds (10-19) -- plausibly worse/more
    variable than seed 0, since the tuning only ever saw seed 0."""
    stats = ['Block area', 'Plot depth', 'Street share', 'Direction\nentropy']
    seed0_dev = [20.7, 14.7, 7.1, 1.4]  # |% deviation from real|, real measured (Table gotic_seed0)
    # Invented predictions: plausibly worse and more variable than seed 0.
    predicted_mean = [28.0, 19.0, 9.0, 6.0]
    predicted_err = [10.0, 6.0, 4.0, 5.0]
    threshold = [1.5 * d for d in seed0_dev]  # criterion 1 band (criteria 2 uses 10% flat for the last two)
    threshold[2] = 10.0
    threshold[3] = 10.0

    x = np.arange(len(stats))
    w = 0.32
    fig, ax = plt.subplots(figsize=(7.5, 4.5), dpi=110)
    fig.patch.set_facecolor('#fcfcfb')
    ax.set_facecolor('#fcfcfb')
    ax.bar(x - w / 2, seed0_dev, width=w, color='#2a78d6', label='Seed 0 (real, tuned)')
    ax.bar(x + w / 2, predicted_mean, width=w, yerr=predicted_err, capsize=4,
           color='#eb6834', label='Seeds 10-19 (MOCK prediction, mean ± range)')
    for i, t in enumerate(threshold):
        ax.plot([i - 0.45, i + 0.45], [t, t], color='#555555', ls='--', lw=1.2)
    ax.annotate('criterion threshold', (3.45, threshold[-1]), xytext=(0, 6),
                textcoords='offset points', fontsize=8, color='#555555', ha='right')
    ax.set_xticks(x)
    ax.set_xticklabels(stats)
    ax.set_ylabel('|deviation from real target| (%)')
    ax.set_title('Held-out confirmation: PREDICTED, not yet measured', loc='left', fontsize=11)
    ax.grid(axis='y', color='#e4e4e2', lw=0.8)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.legend(fontsize=8, loc='upper left')
    watermark(ax, 'MOCK — PREDICTED, NOT MEASURED')
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_unity_ui(path):
    fig, ax = plt.subplots(figsize=(10, 4.2), dpi=110)
    fig.patch.set_facecolor('#fcfcfb')
    ax.set_xlim(0, 20)
    ax.set_ylim(0, 8)
    ax.axis('off')

    def box(x, y, w, h, label, fc='#ffffff'):
        ax.add_patch(plt.Rectangle((x, y), w, h, fill=True, fc=fc, ec='#333333', lw=1.3))
        ax.text(x + w / 2, y + h / 2, label, ha='center', va='center', fontsize=9, wrap=True)

    # Title screen
    box(0.5, 0.5, 8.5, 7, '', fc='#f0f0f0')
    ax.text(4.75, 7.0, 'TITLE SCREEN (rough sketch)', ha='center', fontsize=10, fontweight='bold')
    ax.text(4.75, 5.8, 'Gothic Quarter Generator', ha='center', fontsize=13)
    box(3.0, 4.0, 3.5, 0.8, '[ Explore seed 0 ]')
    box(3.0, 2.9, 3.5, 0.8, '[ Settings ]')
    box(3.0, 1.8, 3.5, 0.8, '[ Quit ]')

    # Settings panel
    box(11.0, 0.5, 8.5, 7, '', fc='#f0f0f0')
    ax.text(15.25, 7.0, 'SETTINGS PANEL (rough sketch)', ha='center', fontsize=10, fontweight='bold')
    box(11.6, 5.6, 7.3, 0.7, 'Location: [ Gothic Quarter v ]')
    box(11.6, 4.6, 7.3, 0.7, 'Seed: [======O---------] 0-19')
    box(11.6, 3.6, 7.3, 0.7, 'Style: [ G3 (block) v ]')
    box(11.6, 2.6, 3.4, 0.7, '[ Build ]')
    box(15.5, 2.6, 3.4, 0.7, '[ Back ]')

    watermark(ax, 'MOCK — UI SKETCH, NOT BUILT', size=20)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


if __name__ == '__main__':
    import os
    out_dir = os.path.join(os.path.dirname(__file__), '..', 'images')
    os.makedirs(out_dir, exist_ok=True)
    plot_predicted_holdout(os.path.join(out_dir, 'mock_predicted_holdout_stats.png'))
    plot_unity_ui(os.path.join(out_dir, 'mock_unity_ui.png'))
    print('wrote', out_dir)
