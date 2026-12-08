"""Add the FLP1H188 eMMC write guard to drivers/mmc/core/block.c (idempotent)."""
P = '/root/hb/kt/drivers/mmc/core/block.c'
t = open(P).read()
if 'wp_below' in t:
    print('already')
    raise SystemExit

old_param = '''module_param(perdev_minors, int, 0444);
MODULE_PARM_DESC(perdev_minors, "Minors numbers to allocate per device");
'''
new_param = old_param + '''
/*
 * Write guard for boards whose signed boot chain lives in the eMMC user area
 * and cannot be recovered in software once overwritten (HiSilicon CA STBs:
 * FPT FLP1H188 keeps miniboot..trustedcore in blocks [0, 0x53000)). Every
 * request that modifies the user area below wp_below, and every modifying
 * request to the hardware boot partitions, is failed before it reaches the
 * card -- whatever issued it (dd, mkfs, parted, an installer, an ioctl).
 * mmc_block.wp_below=0 turns it off.
 */
static unsigned int wp_below = 0x53000;
module_param(wp_below, uint, 0444);
MODULE_PARM_DESC(wp_below, "Refuse writes/erases to user-area blocks below this LBA, and to boot partitions (0 = off)");

static bool mmc_blk_wp_refused(struct mmc_blk_data *md, struct request *req)
{
	enum req_op op = req_op(req);
	bool modifies = op == REQ_OP_WRITE || op == REQ_OP_DISCARD ||
			op == REQ_OP_SECURE_ERASE || op == REQ_OP_WRITE_ZEROES ||
			op == REQ_OP_DRV_OUT;

	if (!wp_below || !modifies)
		return false;
	if (md->area_type & MMC_BLK_DATA_AREA_BOOT)
		return true;
	if (md->area_type != MMC_BLK_DATA_AREA_MAIN)
		return false;
	/* raw ioctls carry their own addresses: refuse them on the user area */
	return op == REQ_OP_DRV_OUT || blk_rq_pos(req) < wp_below;
}
'''
assert old_param in t
t = t.replace(old_param, new_param, 1)

old_issue = '''	ret = mmc_blk_part_switch(card, md->part_type);
	if (ret)
		return MMC_REQ_FAILED_TO_START;

	switch (mmc_issue_type(mq, req)) {'''
new_issue = '''	ret = mmc_blk_part_switch(card, md->part_type);
	if (ret)
		return MMC_REQ_FAILED_TO_START;

	if (mmc_blk_wp_refused(md, req)) {
		pr_err_ratelimited("%s: write guard: refused op %d at block %llu (+%u) (wp_below %u)\\n",
				   md->disk->disk_name, req_op(req),
				   (unsigned long long)blk_rq_pos(req), blk_rq_sectors(req), wp_below);
		blk_mq_end_request(req, BLK_STS_PROTECTION);
		return MMC_REQ_FINISHED;
	}

	switch (mmc_issue_type(mq, req)) {'''
assert old_issue in t
t = t.replace(old_issue, new_issue, 1)
open(P, 'w').write(t)
print('patched')
